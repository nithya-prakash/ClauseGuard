"""The evidence gate on its labeled set: 54 clauses written to be fully, partly or not covered by
the corpus (5 are ambiguous and left out). The threshold was fitted on these clauses, so this is
a description of the fit, not a held-out score.

    python eval/evidence_gate.py
"""

import json

from common import DATA, save, wilson

from app.retrieval import adjusted_score, evidence_is_sufficient, search


def main() -> None:
    clauses = json.loads((DATA / "evidence_sufficiency" / "dataset.json").read_text("utf-8"))["clauses"]
    rows = []
    for c in clauses:
        evidence = search(c["clause_text"])
        rows.append(
            {
                "clause_id": c["clause_id"],
                "coverage": c["coverage_type"],
                "expected": c["expected_sufficient"],
                "predicted": evidence_is_sufficient(evidence, len(c["clause_text"])),
                "adjusted_score": round(adjusted_score(evidence, len(c["clause_text"])) or 0, 3),
            }
        )
    conclusive = [r for r in rows if r["expected"] is not None]
    tp = sum(r["predicted"] and r["expected"] for r in conclusive)
    tn = sum(not r["predicted"] and not r["expected"] for r in conclusive)
    fp = sum(r["predicted"] and not r["expected"] for r in conclusive)
    fn = len(conclusive) - tp - tn - fp
    results = {
        "conclusive_clauses": len(conclusive),
        "ambiguous_left_out": len(rows) - len(conclusive),
        "accuracy": round((tp + tn) / len(conclusive), 3),
        "accuracy_ci95": wilson(tp + tn, len(conclusive)),
        "confusion": {
            "passed_and_covered": tp,
            "blocked_and_not_covered": tn,
            "passed_but_not_covered": fp,
            "blocked_but_covered": fn,
        },
        "clauses_detail": rows,
    }
    save("evidence_gate", results)
    print(json.dumps({k: v for k, v in results.items() if k != "clauses_detail"}, indent=1))


if __name__ == "__main__":
    main()
