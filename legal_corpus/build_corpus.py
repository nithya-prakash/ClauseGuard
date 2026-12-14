"""Fetches the corpus from the official sources and writes legal_corpus/metadata/corpus.json:
11 BGB sections from gesetze-im-internet.de and 4 DSGVO articles from EUR-Lex.

    python legal_corpus/build_corpus.py
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
from lxml import html

BGB_URL = "https://www.gesetze-im-internet.de/bgb/__{}.html"
BGB_SECTIONS = ["305", "305b", "305c", "306", "307", "308", "309", "310", "276", "280", "314"]
DSGVO_URL = "https://eur-lex.europa.eu/legal-content/DE/TXT/HTML/?uri=CELEX:32016R0679"
DSGVO_ARTICLES = ["5", "6", "28", "32"]
HEADERS = {"User-Agent": "ClauseGuard-research-project/0.1 (educational use)"}
OUT = Path(__file__).resolve().parent / "metadata" / "corpus.json"


def get(url: str) -> bytes:
    response = httpx.get(url, headers=HEADERS, timeout=60, follow_redirects=True)
    response.raise_for_status()
    return response.content


def parse_bgb(section: str, page: bytes | str) -> dict:
    tree = html.fromstring(page)
    label, title = tree.xpath("//span[@class='jnenbez']"), tree.xpath("//span[@class='jnentitel']")
    text = "\n\n".join(t for p in tree.xpath("//div[@class='jurAbsatz']") if (t := p.text_content().strip()))
    if not label or not title or not text:
        raise ValueError(f"BGB § {section}: page structure changed")
    return {
        "source": "BGB",
        "section": label[0].text_content().strip(),
        "title": title[0].text_content().strip(),
        "text": text,
        "jurisdiction": "Germany",
        "domain": "contract_law",
        "source_url": BGB_URL.format(section),
        "effective_date": None,
    }


def parse_dsgvo(article: str, tree: html.HtmlElement) -> dict:
    found = tree.xpath(f"//div[@id='art_{article}']")
    if not found:
        raise ValueError(f"Art. {article} DSGVO: page structure changed")
    title = found[0].xpath(".//p[@class='oj-sti-art']")
    text = "\n\n".join(
        t for p in found[0].xpath(".//p[@class='oj-normal']") if (t := p.text_content().strip())
    )
    return {
        "source": "DSGVO",
        "section": f"Art. {article}",
        "title": title[0].text_content().strip() if title else "",
        "text": text,
        "jurisdiction": "European Union",
        "domain": "data_protection",
        "source_url": f"{DSGVO_URL}#art_{article}",
        "effective_date": "2018-05-25",
    }


def main() -> None:
    now = datetime.now(UTC).isoformat()
    passages = [parse_bgb(s, get(BGB_URL.format(s)).decode("iso-8859-1")) for s in BGB_SECTIONS]
    dsgvo = html.fromstring(get(DSGVO_URL))
    passages += [parse_dsgvo(a, dsgvo) for a in DSGVO_ARTICLES]
    corpus = {
        "built_at": now,
        "passage_count": len(passages),
        "passages": [p | {"retrieved_at": now} for p in passages],
    }
    OUT.write_text(json.dumps(corpus, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(passages)} passages -> {OUT}")


if __name__ == "__main__":
    main()
