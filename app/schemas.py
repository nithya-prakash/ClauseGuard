from typing import Literal

from pydantic import BaseModel, Field

Level = Literal["LOW", "MEDIUM", "HIGH"]


class Clause(BaseModel):
    clause_id: str
    section: str | None  # "§ 3", "2.1"; None when the contract has no numbered headings
    heading: str | None
    text: str
    page: int | None  # None for DOCX, which has no fixed pages


class Passage(BaseModel):
    source: str  # "BGB" or "DSGVO"
    section: str  # "§ 307", "Art. 28"
    title: str
    text: str
    source_url: str
    score: float = 0.0


class Classification(BaseModel):
    clause_type: str
    confidence: float
    model: str


class Finding(BaseModel):
    claim: str
    legal_basis: str
    citation: str  # e.g. "§ 307 BGB"
    evidence: str  # quote from the cited passage


class CheckedFinding(Finding):
    citation_verified: bool
    citation_problem: str | None = None


class LLMAssessment(BaseModel):
    """What the model must return. It is validated before anything uses it."""

    risk_level: Level
    findings: list[Finding]
    explanation: str
    confidence: Level


class Assessment(BaseModel):
    status: Literal["ASSESSED", "INSUFFICIENT_EVIDENCE", "ERROR"]
    risk_level: Level | None = None
    confidence: Level | None = None
    explanation: str = ""
    findings: list[CheckedFinding] = []
    evidence: list[Passage] = []


class ClauseResult(BaseModel):
    clause: Clause
    classification: Classification
    assessment: Assessment
    review_reasons: list[str]


class DocumentResult(BaseModel):
    filename: str
    clauses: list[ClauseResult]


class ReviewDecision(BaseModel):
    decision: Literal["CONFIRM", "DISMISS", "ESCALATE"]
    note: str | None = Field(default=None, max_length=500)
