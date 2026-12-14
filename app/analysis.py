"""Runs every clause of a document through classification, retrieval, the evidence gate, the LLM
and the citation checks, and flags the clauses a person should review."""

import threading
from collections.abc import Callable

from app.classify import classify
from app.config import get_settings
from app.reasoning import assess
from app.schemas import Assessment, Clause, ClauseResult, DocumentResult

_one_at_a_time = threading.Lock()  # the models are shared, so documents are analyzed in turn


def review_reasons(assessment: Assessment) -> list[str]:
    if assessment.status == "ERROR":
        return ["analysis_failed"]
    if assessment.status == "INSUFFICIENT_EVIDENCE":
        return ["insufficient_evidence"]
    reasons = []
    if assessment.risk_level in ("MEDIUM", "HIGH"):
        reasons.append(f"risk_{assessment.risk_level.lower()}")
    if any(not f.citation_verified for f in assessment.findings):
        reasons.append("unverified_citation")
    if assessment.confidence == "LOW":
        reasons.append("low_confidence")
    return reasons


def analyze_clause(clause: Clause) -> ClauseResult:
    classification = classify(clause.text, get_settings().classifier)
    try:
        assessment = assess(clause.text, classification.clause_type)
    except Exception as exc:  # one failing clause (e.g. the LLM is unreachable) must not stop the rest
        assessment = Assessment(status="ERROR", explanation=f"{type(exc).__name__}: {exc}")
    return ClauseResult(
        clause=clause,
        classification=classification,
        assessment=assessment,
        review_reasons=review_reasons(assessment),
    )


def analyze(
    filename: str, clauses: list[Clause], on_progress: Callable[[int], None] = lambda done: None
) -> DocumentResult:
    results = []
    with _one_at_a_time:
        for clause in clauses:
            results.append(analyze_clause(clause))
            on_progress(len(results))
    return DocumentResult(filename=filename, clauses=results)
