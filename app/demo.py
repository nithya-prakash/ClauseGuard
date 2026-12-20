"""A Gradio demo of ClauseGuard's first steps, with no LLM and no API key: paste one German
clause and see its type, the BGB/DSGVO passages behind it, and whether the evidence gate
would let the LLM assess it.

    pip install -e ".[demo]"
    python training/train_tfidf.py
    python -m app.demo                     # http://localhost:7860
"""

import json
from functools import lru_cache

import gradio as gr

from app.classify import classify_tfidf, load_tfidf
from app.config import ROOT
from app.retrieval import MIN_ADJUSTED_SCORE, adjusted_score, evidence_is_sufficient, search

EXAMPLE_IDS = [
    "general_terms_severability_short",
    "data_processing_short",
    "liability_limitation_medium",
    "confidentiality_short",
    "non_compete_lexical_trap",
]
DATASET = ROOT / "data" / "benchmark" / "evidence_sufficiency" / "dataset.json"


@lru_cache
def classifier():
    return load_tfidf()


def examples() -> list[str]:
    clauses = {c["clause_id"]: c["clause_text"] for c in json.loads(DATASET.read_text())["clauses"]}
    return [clauses[i] for i in EXAMPLE_IDS]


def screen(text: str) -> tuple[str, list[list[str]], str]:
    text = text.strip()
    if not text:
        return "", [], "Paste a clause first."
    label = classify_tfidf(text, classifier())
    evidence = search(text)
    rows = [
        [str(rank), f"{p.source} {p.section}", p.title, f"{p.score:.2f}"]
        for rank, p in enumerate(evidence, start=1)
    ]
    score = adjusted_score(evidence, len(text))
    if evidence_is_sufficient(evidence, len(text)):
        gate = (
            f"**Enough evidence** (adjusted score {score:.2f} ≥ {MIN_ADJUSTED_SCORE:.2f}): "
            "the full app would now ask the LLM to assess the clause against these passages "
            "and check every citation it gives."
        )
    else:
        gate = (
            f"**Not enough evidence** (adjusted score {score:.2f} < {MIN_ADJUSTED_SCORE:.2f}): "
            "no LLM call. The clause goes to a person as 'insufficient evidence' instead of "
            "getting an answer the corpus cannot support."
        )
    types = len(classifier().classes_)
    kind = f"**{label.clause_type}** (TF-IDF, probability {label.confidence:.2f} across {types} types)"
    return kind, rows, gate


def build() -> gr.Blocks:
    with gr.Blocks(title="ClauseGuard") as demo:
        gr.Markdown(
            "# ClauseGuard: screen one contract clause\n"
            "Classifies a German contract clause, finds the BGB and DSGVO passages behind it "
            "(dense + BM25, fused and reranked) and applies the evidence gate. This demo "
            "stops before the LLM step. The legal corpus has only 15 passages, so many "
            "clauses are correctly rejected. Not legal advice. "
            "[Code and results](https://github.com/nithya-prakash/ClauseGuard)"
        )
        clause = gr.Textbox(label="Clause (German)", lines=5)
        button = gr.Button("Screen clause", variant="primary")
        clause_type = gr.Markdown()
        gate = gr.Markdown()
        evidence = gr.Dataframe(
            headers=["Rank", "Section", "Title", "Rerank score"], label="Evidence", wrap=True
        )
        gr.Examples(examples(), inputs=clause)
        button.click(screen, inputs=clause, outputs=[clause_type, evidence, gate])
    return demo


if __name__ == "__main__":
    build().launch()
