"""15 hand-written queries, each with the passage(s) that answer it, over the 15-passage corpus.

python eval/retrieval.py
"""

import json
import math

from common import DATA, save

from app.retrieval import CANDIDATES, bm25_search, dense_search, fuse, key, rerank


def metrics(ranked: list[str], relevant: set[str]) -> dict[str, float]:
    first = next((i for i, k in enumerate(ranked, start=1) if k in relevant), None)
    dcg = sum(1 / math.log2(i + 1) for i, k in enumerate(ranked[:5], start=1) if k in relevant)
    idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(relevant), 5) + 1))
    return {
        "recall_at_1": float(first == 1),
        "recall_at_3": float(first is not None and first <= 3),
        "recall_at_5": float(first is not None and first <= 5),
        "mrr": 1 / first if first else 0.0,
        "ndcg_at_5": dcg / idcg,
    }


def main() -> None:
    queries = json.loads((DATA / "retrieval" / "queries.json").read_text("utf-8"))["queries"]
    per_method: dict[str, list[dict[str, float]]] = {}
    for q in queries:
        relevant = {f"{r['source']}:{r['section']}" for r in q["relevant"]}
        dense, bm25 = dense_search(q["query"]), bm25_search(q["query"])
        hybrid = fuse([dense, bm25])
        rankings = {
            "dense": dense,
            "bm25": bm25,
            "hybrid_rrf": hybrid,
            "hybrid_rrf_reranked": rerank(q["query"], hybrid[:CANDIDATES]),
        }
        for method, ranking in rankings.items():
            per_method.setdefault(method, []).append(metrics([key(p) for p in ranking], relevant))
    results = {
        method: {m: round(sum(r[m] for r in rows) / len(rows), 3) for m in rows[0]}
        for method, rows in per_method.items()
    }
    save("retrieval", {"queries": len(queries), "corpus_passages": 15, "results": results})
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
