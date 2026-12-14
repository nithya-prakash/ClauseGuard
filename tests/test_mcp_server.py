import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app import mcp_server

ROOT = Path(__file__).resolve().parents[1]


def test_search_returns_passages_with_their_source():
    out = mcp_server.search_legal_corpus("Haftung Vorsatz Ausschluss AGB", top_k=2)
    assert out["disclaimer"] and len(out["results"]) == 2
    assert all(r["source_url"].startswith("https://") and r["retrieved_at"] for r in out["results"])


def test_get_passage_known_and_unknown():
    assert mcp_server.get_passage("BGB", "§ 307")["passage"]["title"] == "Inhaltskontrolle"
    assert "error" in mcp_server.get_passage("BGB", "§ 99999")


def test_the_server_speaks_mcp_over_stdio():
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server"], cwd=str(ROOT))
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            return tools, await session.call_tool("get_passage", {"source": "BGB", "section": "§ 307"})

    tools, result = asyncio.run(run())
    assert tools == {"get_scope", "search_legal_corpus", "get_passage"}
    assert not result.is_error and "Inhaltskontrolle" in str(result.content)
