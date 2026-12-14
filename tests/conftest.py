import json

import pytest
from fastapi.testclient import TestClient

from app import reasoning
from app.config import get_settings
from app.retrieval import corpus


@pytest.fixture(autouse=True)
def _temporary_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def client() -> TestClient:
    from app.api import app

    return TestClient(app)


def passage(section: str):
    return next(p for p in corpus() if p.section == section)


@pytest.fixture
def fake_llm(monkeypatch):
    """Answers every prompt with one MEDIUM finding citing § 307 BGB with a real quote."""
    prompts: list[str] = []
    quote = passage("§ 307").text[:120]

    def answer(prompt: str) -> str:
        prompts.append(prompt)
        return json.dumps(
            {
                "risk_level": "MEDIUM",
                "confidence": "MEDIUM",
                "explanation": "Test answer.",
                "findings": [
                    {
                        "claim": "May disadvantage the other party.",
                        "legal_basis": "§ 307 BGB",
                        "citation": "§ 307 BGB",
                        "evidence": quote,
                    }
                ],
            }
        )

    monkeypatch.setattr(reasoning, "ask_llm", answer)
    return prompts
