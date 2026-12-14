from pathlib import Path

import pytest

from app.config import get_settings

CONTRACT = (
    Path(__file__).resolve().parents[1] / "data" / "benchmark" / "segmentation" / "sample_contract_de.pdf"
)


def upload(client, path=CONTRACT, name=None):
    with open(path, "rb") as f:
        return client.post("/documents", files={"file": (name or path.name, f)})


@pytest.fixture
def analyzed(client, fake_llm):
    response = upload(client)
    assert response.status_code == 202
    return response.json()["id"]


def test_the_web_page_and_health_are_served(client):
    assert "<title>ClauseGuard" in client.get("/").text
    assert client.get("/health").json()["status"] == "ok"


def test_upload_analyzes_every_clause(client, analyzed):
    doc = client.get(f"/documents/{analyzed}").json()
    assert doc["status"] == "done" and doc["clauses_done"] == doc["clauses_total"] == 10
    statuses = {c["assessment"]["status"] for c in doc["result"]["clauses"]}
    assert statuses <= {"ASSESSED", "INSUFFICIENT_EVIDENCE"} and "ASSESSED" in statuses
    assert all(c["review_reasons"] for c in doc["result"]["clauses"])  # every fake answer is MEDIUM
    assert [d["id"] for d in client.get("/documents").json()] == [analyzed]


def test_one_failing_clause_does_not_stop_the_document(client, monkeypatch):
    def unreachable(prompt):
        raise ConnectionError("LLM down")

    monkeypatch.setattr("app.reasoning.ask_llm", unreachable)
    doc = client.get(f"/documents/{upload(client).json()['id']}").json()
    assert doc["status"] == "done"
    assert "analysis_failed" in {r for c in doc["result"]["clauses"] for r in c["review_reasons"]}


def test_review_decisions_are_stored_and_never_change_the_assessment(client, analyzed):
    before = client.get(f"/documents/{analyzed}").json()["result"]
    response = client.post(
        f"/documents/{analyzed}/clauses/c001/review", json={"decision": "ESCALATE", "note": "Ask legal."}
    )
    assert response.status_code == 200
    client.post(f"/documents/{analyzed}/clauses/c001/review", json={"decision": "CONFIRM"})
    doc = client.get(f"/documents/{analyzed}").json()
    assert doc["decisions"]["c001"]["decision"] == "CONFIRM" and doc["result"] == before


@pytest.mark.parametrize(
    ("clause", "body", "status"),
    [
        ("c001", {"decision": "APPROVE_EVERYTHING"}, 422),
        ("c999", {"decision": "CONFIRM"}, 404),
    ],
)
def test_invalid_reviews_are_rejected(client, analyzed, clause, body, status):
    assert client.post(f"/documents/{analyzed}/clauses/{clause}/review", json=body).status_code == status


def test_delete_removes_the_document_its_decisions_and_the_file(client, analyzed):
    client.post(f"/documents/{analyzed}/clauses/c001/review", json={"decision": "DISMISS"})
    assert client.delete(f"/documents/{analyzed}").status_code == 204
    assert client.get(f"/documents/{analyzed}").status_code == 404
    assert not list(get_settings().upload_dir.iterdir())
    assert client.delete(f"/documents/{analyzed}").status_code == 404


def test_bad_uploads_are_rejected_cleanly(client, tmp_path, monkeypatch):
    (tmp_path / "notes.txt").write_text("hello")
    assert upload(client, tmp_path / "notes.txt").status_code == 415
    (tmp_path / "broken.pdf").write_bytes(b"%PDF-1.4 broken")
    assert upload(client, tmp_path / "broken.pdf").status_code == 422
    monkeypatch.setenv("MAX_UPLOAD_MB", "0")
    get_settings.cache_clear()
    assert upload(client).status_code == 413
    assert client.get("/documents").json() == []
