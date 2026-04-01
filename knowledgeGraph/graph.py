import networkx as nx
from pyvis.network import Network

LEVEL_STYLE = {
    "subject": {"color": "#4A90D9", "size": 45, "font_size": 18},
    "chapter": {"color": "#9B59B6", "size": 35, "font_size": 15},
    "topic": {"color": "#27AE60", "size": 25, "font_size": 13},
    "subtopic": {"color": "#E67E22", "size": 18, "font_size": 11},
    "keyword": {"color": "#E74C3C", "size": 12, "font_size": 10},
    "concept": {"color": "#16A085", "size": 18, "font_size": 11},
    "example": {"color": "#F1C40F", "size": 16, "font_size": 10},
    "default": {"color": "#95A5A6", "size": 12, "font_size": 10},
}


def build_graph(relations):
    G = nx.DiGraph()
    node_cache = {}

    def ensure_node(name, level, parent_key=None):
        key = (level, name, parent_key or "")
        if key not in node_cache:
            node_id = f"{level}::{parent_key}::{name}" if parent_key else f"{level}::{name}"
            node_cache[key] = node_id
            G.add_node(node_id, display_name=name, level=level)
        return node_cache[key]

    def find_node_id(levels, name):
        for (level, cached_name, _), node_id in node_cache.items():
            if level in levels and cached_name == name:
                return node_id
        return None

    if not relations:
        return G

    subject_name = relations[0][0]
    subject_id = ensure_node(subject_name, "subject")

    for subj, rel, obj in relations:
        if rel == "HAS_CHAPTER":
            subj_id = subject_id
            obj_id = ensure_node(obj, "chapter", subject_id)
        elif rel == "HAS_TOPIC":
            chapter_id = find_node_id({"chapter"}, subj) or ensure_node(subj, "chapter", subject_id)
            subj_id = chapter_id
            obj_id = ensure_node(obj, "topic", chapter_id)
        elif rel == "HAS_SUBTOPIC":
            topic_id = find_node_id({"topic"}, subj) or ensure_node(subj, "topic", subject_id)
            subj_id = topic_id
            obj_id = ensure_node(obj, "subtopic", topic_id)
        elif rel == "HAS_KEYWORD":
            parent_id = find_node_id({"topic", "subtopic", "concept"}, subj) or ensure_node(subj, "topic", subject_id)
            subj_id = parent_id
            obj_id = ensure_node(obj, "keyword", parent_id)
        else:
            parent_id = find_node_id({"topic", "subtopic", "concept", "example"}, subj) or ensure_node(subj, "topic", subject_id)
            subj_id = parent_id
            child_level = "example" if rel == "EXAMPLE" else "concept"
            obj_id = ensure_node(obj, child_level, parent_id)

        G.add_edge(subj_id, obj_id, label=rel)

    return G


def visualize_graph(G):
    net = Network(
        notebook=False,
        directed=True,
        height="800px",
        width="100%",
        bgcolor="#0F0F23",
        font_color="white",
    )

    net.barnes_hut(
        gravity=-8000,
        central_gravity=0.5,
        spring_length=200,
        spring_strength=0.04,
        damping=0.09,
    )

    for node in G.nodes:
        level = G.nodes[node].get("level", "default")
        style = LEVEL_STYLE.get(level, LEVEL_STYLE["default"])
        display_name = G.nodes[node].get("display_name", node)
        label = display_name if len(display_name) <= 25 else display_name[:22] + "..."
        tooltip = f"[{level.upper()}]\n{display_name}"

        net.add_node(
            node,
            label=label,
            color=style["color"],
            size=style["size"],
            title=tooltip,
            font={"size": style["font_size"], "color": "white"},
        )

    edge_colors = {
        "HAS_CHAPTER": "#9B59B6",
        "HAS_TOPIC": "#27AE60",
        "HAS_SUBTOPIC": "#E67E22",
        "HAS_KEYWORD": "#E74C3C",
        "HAS_OPERATION": "#8E44AD",
        "HAS_FORMULA": "#2C3E50",
        "HAS_PROPERTY": "#27AE60",
        "HAS_TYPE": "#16A085",
        "USES": "#1ABC9C",
        "REQUIRES": "#2980B9",
        "INCLUDES": "#D35400",
        "EXAMPLE": "#F1C40F",
        "PART_OF": "#7F8C8D",
        "PRODUCES": "#2ECC71",
        "CONSISTS_OF": "#34495E",
    }

    for u, v, data in G.edges(data=True):
        rel = data.get("label", "")
        color = edge_colors.get(rel, "#95A5A6")
        width = 3 if rel == "HAS_CHAPTER" else 2 if rel == "HAS_TOPIC" else 1
        net.add_edge(u, v, color=color, width=width, arrows="to", title=rel)

    net.set_options(
        """
    var options = {
      "nodes": { "borderWidth": 2, "shadow": true },
      "edges": {
        "smooth": { "type": "cubicBezier" },
        "shadow": false
      },
      "physics": {
        "barnesHut": {
          "gravitationalConstant": -8000,
          "springLength": 200
        },
        "minVelocity": 0.75
      }
    }
    """
    )

    net.save_graph("graph_output.html")
    print("Hierarchical Graph saved to graph_output.html")
