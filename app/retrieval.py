"""Finds the legal passages behind a clause, and decides whether they are good enough to reason on.

Dense (multilingual-e5 in an in-process Qdrant) and BM25 keyword results are fused with reciprocal
rank fusion; a cross-encoder then reranks the top 10 and the best 5 are kept. The evidence gate
turns the reranker's scores into a yes/no before any LLM call.
"""

import json
import math
import re
from functools import lru_cache
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm
from rank_bm25 import BM25Okapi

from app.config import ROOT
from app.schemas import Passage

CORPUS_PATH = ROOT / "legal_corpus" / "metadata" / "corpus.json"
SCOPE_PATH = ROOT / "legal_corpus" / "metadata" / "scope.json"
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
RERANK_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
CANDIDATES = 10  # from dense and from BM25, and the pool the cross-encoder reranks
EVIDENCE_TOP_K = 5
RRF_K = 60

# Evidence gate: adjusted = top score - 1.5 * ln(clause length) + 1.2 * (top - second score).
# A long clause inflates the cross-encoder's score, and a clear winner is a better sign than
# several near-ties. Fitted on 49 labeled clauses (eval/evidence_gate.py).
MIN_ADJUSTED_SCORE = -4.4164
LENGTH_PENALTY = 1.5
GAP_BONUS = 1.2


@lru_cache
def corpus() -> tuple[Passage, ...]:
    data = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    return tuple(Passage(**p) for p in data["passages"])


@lru_cache
def scope() -> dict[str, Any]:
    result: dict[str, Any] = json.loads(SCOPE_PATH.read_text(encoding="utf-8"))
    return result


def key(p: Passage) -> str:
    return f"{p.source}:{p.section}"


@lru_cache
def embedder() -> Any:
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(EMBEDDING_MODEL)


@lru_cache
def reranker() -> Any:
    from sentence_transformers import CrossEncoder

    return CrossEncoder(RERANK_MODEL)


@lru_cache
def vector_index() -> QdrantClient:
    """The 15 passages are embedded once per process into an in-memory Qdrant."""
    client = QdrantClient(":memory:")
    passages = corpus()
    vectors = embedder().encode([f"passage: {p.text}" for p in passages], normalize_embeddings=True)
    client.create_collection(
        "legal_corpus", vectors_config=qm.VectorParams(size=len(vectors[0]), distance=qm.Distance.COSINE)
    )
    client.upsert(
        "legal_corpus",
        [
            qm.PointStruct(id=i, vector=v.tolist(), payload={"key": key(p)})
            for i, (p, v) in enumerate(zip(passages, vectors, strict=True))
        ],
    )
    return client


def tokenize(text: str) -> list[str]:
    return [t.lower() for t in re.findall(r"[a-zA-ZäöüÄÖÜß]+", text)]


@lru_cache
def bm25_index() -> BM25Okapi:
    return BM25Okapi([tokenize(p.text) for p in corpus()])


def by_key() -> dict[str, Passage]:
    return {key(p): p for p in corpus()}


def dense_search(query: str, top_k: int = CANDIDATES) -> list[Passage]:
    vector = embedder().encode(f"query: {query}", normalize_embeddings=True).tolist()
    hits = vector_index().query_points("legal_corpus", query=vector, limit=top_k).points
    passages = by_key()
    return [passages[h.payload["key"]].model_copy(update={"score": round(h.score, 4)}) for h in hits]  # type: ignore[index]


def bm25_search(query: str, top_k: int = CANDIDATES) -> list[Passage]:
    scores = bm25_index().get_scores(tokenize(query))
    ranked = sorted(zip(corpus(), scores, strict=True), key=lambda x: x[1], reverse=True)
    return [p.model_copy(update={"score": round(float(s), 4)}) for p, s in ranked[:top_k] if s > 0]


def fuse(rankings: list[list[Passage]], k: int = RRF_K) -> list[Passage]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, p in enumerate(ranking, start=1):
            scores[key(p)] = scores.get(key(p), 0.0) + 1.0 / (k + rank)
    passages = by_key()
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    return [passages[k_].model_copy(update={"score": round(s, 4)}) for k_, s in ranked]


def rerank(query: str, candidates: list[Passage]) -> list[Passage]:
    if not candidates:
        return []
    scores = reranker().predict([(query, c.text) for c in candidates])
    ranked = sorted(zip(candidates, scores, strict=True), key=lambda x: x[1], reverse=True)
    return [c.model_copy(update={"score": round(float(s), 4)}) for c, s in ranked]


def search(query: str, top_k: int = EVIDENCE_TOP_K) -> list[Passage]:
    hybrid = fuse([dense_search(query), bm25_search(query)])
    return rerank(query, hybrid[:CANDIDATES])[:top_k]


def adjusted_score(evidence: list[Passage], clause_length: int) -> float | None:
    if not evidence:
        return None
    top = evidence[0].score
    gap = top - evidence[1].score if len(evidence) > 1 else 0.0
    return top - LENGTH_PENALTY * math.log(max(clause_length, 1)) + GAP_BONUS * gap


def evidence_is_sufficient(evidence: list[Passage], clause_length: int) -> bool:
    score = adjusted_score(evidence, clause_length)
    return score is not None and score >= MIN_ADJUSTED_SCORE
