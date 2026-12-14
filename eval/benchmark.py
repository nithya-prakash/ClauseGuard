"""63 hand-labeled clauses in 5 contracts: segmentation, clause type (TF-IDF vs LoRA) and whether
the evidence gate agrees with a human on corpus coverage. Also the 20-example held-out split.

    python eval/benchmark.py
"""

import json

from common import DATA, ROOT, save, wilson
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import f1_score
from sklearn.metrics.pairwise import cosine_similarity

from app.classify import LABELS, classify_lora, classify_tfidf
from app.documents import read_clauses
from app.retrieval import evidence_is_sufficient, search

TRAIN = ROOT / "training" / "datasets" / "clause_classification"


def contracts() -> list[dict]:
    original = json.loads((DATA / "end_to_end" / "ground_truth.json").read_text(encoding="utf-8"))
    out = [
        {
            "id": "original_dienstleistungsvertrag",
            "pdf": ROOT / original["contract"],
            "clauses": [
                {
                    "section": c["section"],
                    "clause_type": c["expected_clause_type"],
                    "corpus_covered": c["corpus_covered"],
                }
                for c in original["clauses"]
            ],
        }
    ]
    source = json.loads((DATA / "contracts" / "contracts_source.json").read_text(encoding="utf-8"))
    out += [
        {"id": c["id"], "pdf": DATA / "contracts" / f"{c['id']}.pdf", "clauses": c["clauses"]}
        for c in source["contracts"]
    ]
    return out


def scores(y: list[str], pred: list[str]) -> dict:
    k = sum(a == b for a, b in zip(y, pred, strict=True))
    return {
        "accuracy": round(k / len(y), 3),
        "accuracy_ci95": wilson(k, len(y)),
        "macro_f1": round(float(f1_score(y, pred, labels=LABELS, average="macro", zero_division=0)), 3),
    }


def overlap_with_training(texts: list[str]) -> list[float]:
    """Max char-n-gram similarity of each clause to the 120 training clauses."""
    train = [e["text"] for e in json.loads((TRAIN / "dataset.json").read_text("utf-8"))["examples"]]
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)).fit(train + texts)
    return [float(s.max()) for s in cosine_similarity(vec.transform(texts), vec.transform(train))]


def main() -> None:
    rows, exact = [], 0
    for contract in contracts():
        clauses = read_clauses(contract["pdf"])
        labels = contract["clauses"]
        exact += len(clauses) == len(labels) and all(
            c.section == lab["section"] for c, lab in zip(clauses, labels, strict=False)
        )
        by_section = {c.section: c for c in clauses}
        for lab in labels:
            if (clause := by_section.get(lab["section"])) is None:
                continue
            rows.append(
                {
                    "contract": contract["id"],
                    "section": lab["section"],
                    "text": clause.text,
                    "expected_type": lab["clause_type"],
                    "expected_covered": lab["corpus_covered"],
                    "tfidf": classify_tfidf(clause.text).clause_type,
                    "lora": classify_lora(clause.text).clause_type,
                    "sufficient": evidence_is_sufficient(search(clause.text), len(clause.text)),
                }
            )
    y = [r["expected_type"] for r in rows]
    overlap = overlap_with_training([r["text"] for r in rows])
    unseen = [r for r, o in zip(rows, overlap, strict=True) if o <= 0.6]
    gate_ok = sum(r["sufficient"] == r["expected_covered"] for r in rows)
    test = json.loads((TRAIN / "test.json").read_text(encoding="utf-8"))
    y_test = [ex["clause_type"] for ex in test]
    results = {
        "contracts": 5,
        "clauses": len(rows),
        "segmentation_exact_contracts": exact,
        "tfidf": scores(y, [r["tfidf"] for r in rows]),
        "lora": scores(y, [r["lora"] for r in rows]),
        "clauses_unlike_training_data": {
            "n": len(unseen),
            "rule": "max char 3-5-gram TF-IDF cosine to the training clauses <= 0.6",
            "tfidf_accuracy": round(sum(r["tfidf"] == r["expected_type"] for r in unseen) / len(unseen), 3),
            "lora_accuracy": round(sum(r["lora"] == r["expected_type"] for r in unseen) / len(unseen), 3),
        },
        "held_out_split": {
            "n": len(test),
            "tfidf_macro_f1": scores(y_test, [classify_tfidf(ex["text"]).clause_type for ex in test])[
                "macro_f1"
            ],
            "lora_macro_f1": scores(y_test, [classify_lora(ex["text"]).clause_type for ex in test])[
                "macro_f1"
            ],
        },
        "evidence_gate": {
            "accuracy": round(gate_ok / len(rows), 3),
            "accuracy_ci95": wilson(gate_ok, len(rows)),
            "covered_clauses": sum(r["expected_covered"] for r in rows),
        },
        "clauses_detail": [{k: v for k, v in r.items() if k != "text"} for r in rows],
    }
    save("benchmark", results)
    print(json.dumps({k: v for k, v in results.items() if k != "clauses_detail"}, indent=1))


if __name__ == "__main__":
    main()
