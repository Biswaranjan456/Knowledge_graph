import shutil
import os
from fastapi import FastAPI, UploadFile, File, Query
from fastapi.responses import HTMLResponse
from nlp import extract_entities_relations
from graph import build_graph, visualize_graph
from db import save_to_neo4j

app = FastAPI()


@app.get("/")
def home():
    return {"message": "Knowledge Graph API Running 🚀"}


@app.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    subject_name: str = Query(
        default="Subject",
        description="Subject naam — e.g. 'Science Class 7'"
    )
):
    file_path = f"temp_{file.filename}"
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        print(f"\n📥 File: {file.filename}")
        print(f"📚 Subject: {subject_name}")

        # NLP — PDF path directly pass karo
        entities, relations = extract_entities_relations(
            pdf_path=file_path,
            subject_name=subject_name
        )

        if not relations:
            raise Exception("No relations found. Check PDF structure.")

        # Graph banao
        G = build_graph(relations)
        visualize_graph(G)

        # Neo4j save karo
        save_to_neo4j(relations, subject_name=subject_name)

        # Hierarchy summary banao
        chapters = [r[2] for r in relations if r[1] == "HAS_CHAPTER"]
        topics = [r[2] for r in relations if r[1] == "HAS_TOPIC"]
        subtopics = [r[2] for r in relations if r[1] == "HAS_SUBTOPIC"]
        keywords = [r[2] for r in relations if r[1] == "HAS_KEYWORD"]

        return {
            "subject": subject_name,
            "hierarchy_summary": {
                "chapters": len(chapters),
                "topics": len(topics),
                "subtopics": len(subtopics),
                "keywords": len(keywords),
            },
            "sample_chapters": chapters[:5],
            "sample_topics": topics[:5],
            "message": "✅ Hierarchical Knowledge Graph created!"
        }

    except Exception as e:
        print("❌ ERROR:", str(e))
        return {"error": str(e)}

    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


@app.get("/graph", response_class=HTMLResponse)
def get_graph():
    try:
        with open("graph_output.html", "r") as f:
            return f.read()
    except FileNotFoundError:
        return HTMLResponse(
            content="<h3>Graph not found. Upload a PDF first.</h3>",
            status_code=404
        )
@app.post("/debug-pdf")
async def debug_pdf(file: UploadFile = File(...)):
    """PDF ka raw contents text dekho — diagnose ke liye"""
    file_path = f"temp_debug_{file.filename}"
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        from nlp import extract_pdf_text, get_contents_text
        pages, _ = extract_pdf_text(file_path)
        contents = get_contents_text(pages)

        return {
            "total_pages": len(pages),
            "contents_preview": contents[:2000],
            "first_page": pages[0]["text"][:500] if pages else ""
        }
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)