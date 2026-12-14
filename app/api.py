import uuid
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app import store
from app.analysis import analyze
from app.config import get_settings
from app.documents import DocumentError, read_clauses
from app.retrieval import scope
from app.schemas import Clause, ReviewDecision

app = FastAPI(title="ClauseGuard", description="First-pass risk screening for German contracts.")
STATIC = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    s = get_settings()
    return {"status": "ok", "llm_model": s.llm_model, "classifier": s.classifier}


@app.get("/scope")
def legal_scope() -> dict[str, Any]:
    return scope()


def run_analysis(doc_id: str, filename: str, clauses: list[Clause]) -> None:
    try:
        result = analyze(filename, clauses, lambda done: store.set_progress(doc_id, done))
        store.finish(doc_id, result.model_dump())
    except Exception as exc:
        store.finish(doc_id, None, error=f"{type(exc).__name__}: {exc}")


@app.post("/documents", status_code=202)
async def upload(file: UploadFile, background: BackgroundTasks) -> dict[str, Any]:
    s = get_settings()
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".pdf", ".docx"):
        raise HTTPException(415, "Upload a PDF or DOCX file.")
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {s.max_upload_mb} MB.")
    doc_id = uuid.uuid4().hex
    s.upload_dir.mkdir(parents=True, exist_ok=True)
    path = s.upload_dir / f"{doc_id}{suffix}"
    path.write_bytes(data)
    try:
        clauses = read_clauses(path)
    except DocumentError as exc:
        path.unlink()
        raise HTTPException(422, str(exc)) from exc
    if not clauses:
        path.unlink()
        raise HTTPException(422, "No text found in the document.")
    filename = Path(file.filename or "").name
    store.add_document(doc_id, filename, str(path), len(clauses))
    background.add_task(run_analysis, doc_id, filename, clauses)
    return {"id": doc_id, "filename": filename, "clauses": len(clauses), "status": "analyzing"}


@app.get("/documents")
def documents() -> list[dict[str, Any]]:
    return store.list_documents()


def get_or_404(doc_id: str) -> dict[str, Any]:
    doc = store.get_document(doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found.")
    return doc


@app.get("/documents/{doc_id}")
def document(doc_id: str) -> dict[str, Any]:
    doc = get_or_404(doc_id)
    doc.pop("path")
    return doc


@app.post("/documents/{doc_id}/clauses/{clause_id}/review")
def review(doc_id: str, clause_id: str, body: ReviewDecision) -> dict[str, Any]:
    """Records a person's decision. It never changes the AI's assessment."""
    doc = get_or_404(doc_id)
    if doc["status"] != "done":
        raise HTTPException(409, "The analysis has not finished.")
    if clause_id not in {c["clause"]["clause_id"] for c in doc["result"]["clauses"]}:
        raise HTTPException(404, "Clause not found.")
    store.save_decision(doc_id, clause_id, body.decision, body.note)
    return get_or_404(doc_id)["decisions"][clause_id]


@app.delete("/documents/{doc_id}", status_code=204)
def delete(doc_id: str) -> None:
    path = store.delete_document(doc_id)
    if path is None:
        raise HTTPException(404, "Document not found.")
    Path(path).unlink(missing_ok=True)
