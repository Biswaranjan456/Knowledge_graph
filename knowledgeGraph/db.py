import os
import re
from pathlib import Path

from neo4j import GraphDatabase
from neo4j.exceptions import AuthError

NEO4J_URI="neo4j+s://c207a5fb.databases.neo4j.io"
NEO4J_USER="neo4j"
NEO4J_PASSWORD="XV4Yds5i7HofSgOrRr-h1uZjAW4GUZZ65z0UjmX6lms"

REL_TO_CHILD_LABEL = {
    "HAS_CHAPTER": "Chapter",
    "HAS_TOPIC": "Topic",
    "HAS_SUBTOPIC": "SubTopic",
    "HAS_KEYWORD": "Keyword",
    "HAS_OPERATION": "Concept",
    "HAS_FORMULA": "Concept",
    "HAS_PROPERTY": "Concept",
    "HAS_TYPE": "Concept",
    "USES": "Concept",
    "REQUIRES": "Concept",
    "INCLUDES": "Concept",
    "EXAMPLE": "Example",
    "PART_OF": "Concept",
    "PRODUCES": "Concept",
    "CONSISTS_OF": "Concept",
}


def _load_env_from_project_root():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _get_neo4j_settings():
    _load_env_from_project_root()

    uri = os.getenv("NEO4J_URI", "").strip()
    user = os.getenv("NEO4J_USERNAME", "").strip() or os.getenv("NEO4J_USER", "").strip()
    password = os.getenv("NEO4J_PASSWORD", "").strip()

    missing = [
        key
        for key, value in {
            "NEO4J_URI": uri,
            "NEO4J_USERNAME": user,
            "NEO4J_PASSWORD": password,
        }.items()
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing Neo4j configuration: "
            + ", ".join(missing)
            + ". Add them to environment variables or the project .env file."
        )

    return uri, user, password


def _connect_driver(uri, user, password):
    attempts = [uri]
    if uri.startswith("neo4j+s://"):
        attempts.append(uri.replace("neo4j+s://", "bolt+s://", 1))
        attempts.append(uri.replace("neo4j+s://", "neo4j+ssc://", 1))
        attempts.append(uri.replace("neo4j+s://", "bolt+ssc://", 1))
    elif uri.startswith("neo4j+ssc://"):
        attempts.append(uri.replace("neo4j+ssc://", "bolt+ssc://", 1))

    last_error = None
    for candidate_uri in attempts:
        driver = GraphDatabase.driver(candidate_uri, auth=(user, password))
        try:
            driver.verify_connectivity()
            if candidate_uri != uri:
                print(f"Connected using direct driver fallback: {candidate_uri}")
            return driver
        except Exception as exc:
            driver.close()
            last_error = exc
            error_text = str(exc).lower()
            can_retry = (
                "routing information" in error_text
                or "certificate" in error_text
                or "encrypted connection" in error_text
            )
            if not can_retry or candidate_uri == attempts[-1]:
                raise

    raise last_error


def get_node_label(node, relations, subject_name):
    if node == subject_name:
        return "Subject"

    incoming = [relation[1] for relation in relations if relation[2] == node]
    for rel, label in REL_TO_CHILD_LABEL.items():
        if rel in incoming:
            return label
    return "Entity"


def get_object_label_for_relation(rel):
    return REL_TO_CHILD_LABEL.get(rel, "Entity")


def _materialize_nodes(relations, subject_name):
    node_cache = {}
    materialized = []

    def ensure_node(name, label, parent_uid=None):
        key = (label, name, parent_uid or "")
        if key not in node_cache:
            prefix = label.lower()
            if parent_uid:
                uid = f"{prefix}::{parent_uid}::{name}"
            else:
                uid = f"{prefix}::{name}"
            node_cache[key] = {"uid": uid, "name": name, "label": label}
        return node_cache[key]

    def find_existing_node(name, label):
        direct = node_cache.get((label, name, ""))
        if direct:
            return direct

        for (cached_label, cached_name, _), value in list(node_cache.items()):
            if cached_label == label and cached_name == name:
                return value
        return None

    subject_node = ensure_node(subject_name, "Subject")

    for subj, rel, obj in relations:
        safe_rel = re.sub(r"[^A-Z0-9_]", "_", rel.upper())

        if rel == "HAS_CHAPTER":
            subj_node = subject_node
            obj_node = ensure_node(obj, "Chapter", subject_node["uid"])
        else:
            subj_label = get_node_label(subj, relations, subject_name)
            obj_label = get_object_label_for_relation(rel)
            subj_node = find_existing_node(subj, subj_label) or ensure_node(subj, subj_label)
            obj_node = ensure_node(obj, obj_label, subj_node["uid"])

        materialized.append((subj_node, safe_rel, obj_node))

    return materialized


def save_to_neo4j(relations, subject_name="Subject"):
    driver = None
    try:
        neo4j_uri, neo4j_user, neo4j_password = _get_neo4j_settings()
        driver = _connect_driver(neo4j_uri, neo4j_user, neo4j_password)
        print("Connected to Neo4j Aura")

        with driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            print("Old data cleared")

            session.run(
                "MERGE (s:Subject {uid: $uid}) SET s.name = $name",
                uid=f"subject::{subject_name}",
                name=subject_name,
            )
            print(f"Subject node created: {subject_name}")

            saved = 0
            errors = 0

            materialized_relations = _materialize_nodes(relations, subject_name)
            for subj_node, safe_rel, obj_node in materialized_relations:
                query = """
                MERGE (a:{subj_label} {{uid: $subj_uid}})
                SET a.name = $subj_name
                MERGE (b:{obj_label} {{uid: $obj_uid}})
                SET b.name = $obj_name
                MERGE (a)-[:{safe_rel}]->(b)
                """.format(
                    subj_label=subj_node["label"],
                    obj_label=obj_node["label"],
                    safe_rel=safe_rel,
                )

                try:
                    session.run(
                        query,
                        subj_uid=subj_node["uid"],
                        subj_name=subj_node["name"],
                        obj_uid=obj_node["uid"],
                        obj_name=obj_node["name"],
                    )
                    saved += 1
                except Exception as exc:
                    errors += 1
                    print(f"  Skip: {subj_node['name'][:30]} -> {obj_node['name'][:30]} | {exc}")

            print(f"\nSaved {saved}/{len(relations)} relations")
            if errors:
                print(f"{errors} errors skipped")

            counts = session.run(
                """
                MATCH (n)
                RETURN labels(n)[0] as label, count(n) as count
                ORDER BY count DESC
                """
            )
            print("\nNeo4j node counts:")
            for record in counts:
                print(f"   {record['label']}: {record['count']}")

        print("\nRun this in Aura Browser to inspect the graph:")
        print("   MATCH (n) RETURN n LIMIT 200")
        print("\nHierarchy query:")
        print("   MATCH p=(s:Subject)-[:HAS_CHAPTER]->(c)-[:HAS_TOPIC]->(t)")
        print("   RETURN p LIMIT 100")

    except AuthError as exc:
        print("Neo4j ERROR: Authentication failed. Update NEO4J_USER/NEO4J_PASSWORD in .env.")
        raise RuntimeError(
            "Neo4j authentication failed. Check NEO4J_USER and NEO4J_PASSWORD in .env."
        ) from exc
    except Exception as exc:
        print("Neo4j ERROR:", str(exc))
        raise

    finally:
        if driver:
            driver.close()
