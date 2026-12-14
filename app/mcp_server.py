"""Read-only MCP server over the legal corpus: python -m app.mcp_server (stdio).

Tools return the stored BGB/DSGVO passages word for word with their source URL and retrieval date,
and never generate legal text. Search is BM25, so no model download is needed.
"""

import json
from functools import lru_cache
from typing import Any

from mcp.server.mcpserver import MCPServer

from app.retrieval import CORPUS_PATH, bm25_search, scope

mcp = MCPServer("clauseguard-legal-corpus")
FIELDS = ("source", "section", "title", "text", "source_url", "retrieved_at")


@lru_cache
def raw_passages() -> dict[tuple[str, str], dict[str, Any]]:
    data = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    return {(p["source"], p["section"]): {f: p[f] for f in FIELDS} for p in data["passages"]}


@mcp.tool()
def get_scope() -> dict:
    """Which statutes and sections the corpus covers, what it does not, and the disclaimer."""
    return scope()


@mcp.tool()
def search_legal_corpus(query: str, top_k: int = 3) -> dict:
    """BM25 keyword search over the BGB/DSGVO passages; returns them word for word."""
    hits = bm25_search(query, top_k=max(1, min(top_k, 10)))
    results = [raw_passages()[(h.source, h.section)] | {"score": h.score} for h in hits]
    return {"disclaimer": scope()["disclaimer"], "results": results}


@mcp.tool()
def get_passage(source: str, section: str) -> dict:
    """One passage, e.g. source='BGB', section='§ 307'."""
    passage = raw_passages().get((source, section))
    if passage is None:
        return {
            "error": f"{source} {section} is not in the corpus (see get_scope).",
            "disclaimer": scope()["disclaimer"],
        }
    return {"disclaimer": scope()["disclaimer"], "passage": passage}


if __name__ == "__main__":
    mcp.run()
