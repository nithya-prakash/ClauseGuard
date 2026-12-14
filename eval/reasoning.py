"""LLM reasoning and citation checks on 8 clauses whose relevant section a human confirmed.
Uses the configured LLM (LLM_BASE_URL / LLM_MODEL). No risk level is scored: deciding whether a
clause is risky is a legal judgment this project cannot label.

    python eval/reasoning.py
"""

import json
from collections import Counter

from common import DATA, save

from app.classify import classify_tfidf
from app.config import get_settings
from app.reasoning import assess, parse_citation


def main() -> None:
    clauses = json.loads((DATA / "reasoning" / "dataset.json").read_text("utf-8"))["clauses"]
    rows = []
    for c in clauses:
        a = assess(c["clause_text"], classify_tfidf(c["clause_text"]).clause_type)
        cited = {parse_citation(f.citation) for f in a.findings}
        rows.append(
            {
                "clause_id": c["clause_id"],
                "status": a.status,
                "risk_level": a.risk_level,
                "expected_section": c["expected_primary_citation_section"],
                "cites_expected_section": any(
                    s and s[1] == c["expected_primary_citation_section"] for s in cited
                ),
                "findings": len(a.findings),
                "verified": sum(f.citation_verified for f in a.findings),
                "problems": [f.citation_problem for f in a.findings if f.citation_problem],
            }
        )
        print(rows[-1])
    assessed = [r for r in rows if r["status"] == "ASSESSED"]
    findings = sum(r["findings"] for r in assessed)
    verified = sum(r["verified"] for r in assessed)
    results = {
        "model": get_settings().llm_model,
        "clauses": len(rows),
        "passed_evidence_gate": sum(r["status"] != "INSUFFICIENT_EVIDENCE" for r in rows),
        "valid_schema": len(assessed),
        "cites_the_expected_section": sum(r["cites_expected_section"] for r in assessed),
        "findings": findings,
        "citations_verified": verified,
        "citation_verified_rate": round(verified / findings, 3) if findings else None,
        "risk_levels": dict(Counter(r["risk_level"] for r in assessed)),
        "clauses_detail": rows,
    }
    save("reasoning", results)
    print(json.dumps({k: v for k, v in results.items() if k != "clauses_detail"}, indent=1))


if __name__ == "__main__":
    main()
