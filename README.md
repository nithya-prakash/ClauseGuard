# ClauseGuard

First-pass risk screening for German contracts. It splits a contract into clauses, classifies each one, finds the BGB and DSGVO passages behind it, and only lets an LLM assess the clause when the evidence is good enough. Every citation the LLM makes is then checked against the statute. **Not legal advice.**

[![CI](https://github.com/nithya-prakash/ClauseGuard/actions/workflows/ci.yml/badge.svg)](https://github.com/nithya-prakash/ClauseGuard/actions/workflows/ci.yml) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue) ![License MIT](https://img.shields.io/badge/license-MIT-green)

![Uploading a 10-clause contract, reading the cited findings, and recording review decisions](docs/demo.gif)

*Recorded in Chrome against this version in real time, with no cuts or speed-up, using `openai/gpt-oss-120b` on Groq. The sample contract has 10 clauses: 3 pass the evidence gate and go to the LLM, 7 do not. The recording script retakes a run when no clause comes out MEDIUM or HIGH with a verified citation, or when a clause fails; the review decisions in it are made by the script.*

> ClauseGuard gives an AI-assisted screening signal. It does not decide whether a contract is legally valid.

## Results

Every number comes from a script in `eval/` that writes to `reports/`. The benchmarks are small and were written and labeled by the person who built the system, so read them as "the pipeline works", not as accuracy claims.

| What | Result | Data |
|---|---|---|
| Clause splitting | exact on **5 of 5** contracts | 63 clauses |
| Clause type, TF-IDF vs LoRA | accuracy **0.63** [0.51, 0.74] vs 0.49 [0.37, 0.61]; macro F1 0.65 vs 0.49 | 63 clauses |
| the same, on clauses unlike the training data | 0.59 vs 0.47 | 53 of the 63 |
| the same, held-out split of the training data | macro F1 0.55 vs 0.63 | 20 clauses |
| Retrieval: dense + BM25 + RRF + cross-encoder | Recall@1 **0.87**, Recall@5 **1.00**, NDCG@5 0.95 (dense alone: 0.80, 0.93, 0.88) | 15 queries, 15 passages |
| Evidence gate agrees with a human on coverage | **0.79** [0.68, 0.88] | 63 clauses |
| the same, on the clauses it was fitted on | 0.86 | 49 clauses |
| LLM reasoning (`gpt-oss-120b`) | 8 of 8 valid answers; 7 of 8 cite the section a human chose; **8 of 10** citations verified | 8 clauses |

- **LoRA does not beat TF-IDF** on the 63 clauses, so TF-IDF is the default (`CLASSIFIER=lora` switches). LoRA's numbers also move with each retraining: 0.49 to 0.56 accuracy across runs.
- **Retrieval is at its ceiling** because the corpus has only 15 passages; the reranker's gain at Recall@1 is a weak signal.
- **The first reasoning run verified only 4 of 10 citations.** The model shortened correct quotes with "..." and wrote citations like "§ 28 Art. 28 DSGVO"; the checker now handles both. The remaining 2 failures are real paraphrases. Each run is one pass at temperature 0. Risk levels are not scored, because deciding whether a clause is risky is a legal judgment this project cannot label.

## How it works

```mermaid
flowchart LR
    A[PDF or DOCX] --> B[Split into clauses]
    B --> C[TF-IDF classifier]
    B --> D[Dense + BM25, RRF, cross-encoder]
    D --> E{Evidence gate}
    E -- not enough --> F[No LLM call]
    E -- enough --> G[LLM, JSON schema]
    G --> H[Citation checks]
    F --> I[Flags for human review]
    H --> I
```

1. **Splitting** ([app/documents.py](app/documents.py)): pdfplumber or python-docx, running headers and footers removed, split at German clause headings (`§ 3`, `Art. 5`, `3.2`, `(1)`). Scanned PDFs, broken files and zip-bomb DOCX files are rejected.
2. **Retrieval** ([app/retrieval.py](app/retrieval.py)): `multilingual-e5-small` in an in-process Qdrant and BM25, fused with reciprocal rank fusion; `mmarco-mMiniLMv2` reranks the top 10 and keeps 5.
3. **Evidence gate**: `top score − 1.5 · ln(clause length) + 1.2 · (top − second score) ≥ −4.42`. A long clause inflates the reranker's score, and a clear winner is a better sign than near-ties. Below the threshold the LLM is never called.
4. **LLM** ([app/reasoning.py](app/reasoning.py)): any OpenAI-compatible API (local Ollama by default, or Groq). It sees the 2 best-matching paragraphs of each of the top 3 statutes, which keeps a prompt under 4,000 characters; whole statutes made it up to 31,000 and hit Groq's free limit of 8,000 tokens a minute. The clause sits inside a tag with a random boundary, and the prompt says never to follow instructions in it. An answer that breaks the schema is retried once.
5. **Citation checks**: the cited section must exist in the corpus, be among the passages the LLM saw, agree with the finding's own legal basis, and the quote must appear word for word (pieces between "..." in order).
6. **Review** ([app/analysis.py](app/analysis.py)): a clause is flagged for MEDIUM or HIGH risk, an unverified citation, low model confidence, missing evidence or a failure. A reviewer confirms, dismisses or escalates; decisions are stored next to the AI's assessment and never change it.

Stack: FastAPI, SQLite, Qdrant (in-process), scikit-learn, PEFT LoRA on `distilbert-base-multilingual-cased`, sentence-transformers, the `openai` client, MCP.

## Quickstart

```bash
pip install -e ".[dev]"
python training/train_tfidf.py      # seconds
python training/train_lora.py       # optional, about a minute on an Apple-silicon Mac
cp .env.example .env                # local Ollama by default; or add your Groq key there
uvicorn app.api:app --port 8000     # then open http://localhost:8000
```

The first analysis downloads two models of about 470 MB each (LoRA adds 540 MB). With a local model, each clause that passes the gate takes much longer than on Groq.

| Endpoint | |
|---|---|
| `POST /documents` | upload a PDF or DOCX; the analysis starts in the background |
| `GET /documents/{id}` | progress, the result per clause, and review decisions |
| `POST /documents/{id}/clauses/{clause}/review` | `CONFIRM`, `DISMISS` or `ESCALATE`, with an optional note |
| `DELETE /documents/{id}` | removes the document, its decisions and the uploaded file |
| `GET /scope` | which BGB sections and DSGVO articles are covered |

`python -m app.mcp_server` runs a read-only MCP server over the corpus (search, get a passage, scope) with each passage's source URL.

`python -m app.demo` (after `pip install -e ".[demo]"`) starts a Gradio page at http://localhost:7860 for one clause at a time: its type, the five passages behind it with their rerank scores, and the evidence gate's decision. It stops before the LLM step, so it needs no API key. `./space/deploy.sh <hf-user>/ClauseGuard` publishes the same page as a Hugging Face Space, uploading only what the demo uses; Gradio Spaces now need a Hugging Face PRO plan.

## Evaluation

```bash
python eval/benchmark.py       # splitting, TF-IDF vs LoRA, evidence gate on 63 clauses
python eval/evidence_gate.py   # the gate on its 49 labeled clauses
python eval/retrieval.py       # 15 queries, 4 retrieval methods
python eval/reasoning.py       # needs an LLM in .env
pytest                         # 58 tests; CI also runs ruff, mypy and pip-audit
```

The corpus is 11 BGB sections from gesetze-im-internet.de and 4 DSGVO articles from EUR-Lex, fetched by [legal_corpus/build_corpus.py](legal_corpus/build_corpus.py); each passage keeps its source URL and retrieval date.

## EU AI Act

An engineering checklist, not a legal assessment. The use cases the AI Act lists as high-risk include AI used by or for a judicial authority to research and apply the law (Annex III point 8(a)); ClauseGuard is built for a first-pass screen of business contracts before a person reads them, not for that. A deployer who used it for something Annex III does list, for example decisions about workers' terms (point 4), would have to assess it again. Article 4 (AI literacy of the people who use it) applies either way and is the deployer's job.

If a deployment were high-risk, this is what the code already gives and what is missing:

| Article | In this repo | Missing |
|---|---|---|
| 9 Risk management | The evidence gate keeps the LLM away from clauses the corpus cannot support; failures and weak answers are flagged, never hidden | A written, maintained risk register |
| 10 Data | Clause labels, gate labels and retrieval queries are in `eval/` with their sizes and who labeled them | Independent labels; everything was labeled by the builder |
| 12 Record-keeping | Each document's full result (clause type and confidence, retrieved passages with scores, the LLM's answer, every citation check, the reasons for review) and each review decision with its time are stored in SQLite | The gate score and who reviewed; a second decision overwrites the first; no retention policy |
| 13 Information for deployers | The Results table with confidence intervals, the Limitations, and per-clause reasons for every flag | Instructions for use written for a non-technical deployer |
| 14 Human oversight | Risky, unverified, low-confidence and failed clauses are flagged for a reviewer, who confirms, dismisses or escalates; the decision is stored next to the AI's assessment and never changes it | Reviewer training; a check on whether reviewers just confirm |
| 15 Accuracy, robustness, cybersecurity | Citations are checked against the statute word for word; the clause is fenced off in the prompt; broken files and zip bombs are rejected | Login and access control; prompt injection is mitigated, not measured |
| 50 Transparency | The page says it is AI-assisted and not legal advice, and every model answer carries an "AI FINDING" label | No machine-readable marking of generated text |

Contracts often contain personal data. With Groq configured, each clause that passes the gate is sent to Groq; the default local Ollama keeps everything on the machine.

## Limitations

- All benchmarks are small and labeled by the builder; there is no independent test set.
- The corpus covers 15 passages. Clauses on payment, IP or confidentiality mostly have no matching law in it, so they are flagged as "not enough evidence" rather than assessed.
- The gate threshold was fitted on 49 clauses; it misses 6 of 32 covered ones there.
- The reasoning evaluation is 8 clauses and one model; the model said LOW for all 8, and nothing checks whether that is right.

## Project history

On 2026-12-14 this repo was cut from about 8,400 lines to about 1,550. The earlier version is in the git history before that date. It also had a Next.js UI, Postgres with Alembic, a Qdrant server, Celery and Redis, a LangGraph review flow, a Neo4j cross-reference graph (no measured gain), a PDF report, rate limiting, the Anthropic SDK and Docker Compose.

## License

MIT, see [LICENSE](LICENSE).
