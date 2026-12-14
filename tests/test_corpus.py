import json

from lxml import html

from legal_corpus.build_corpus import OUT, parse_bgb, parse_dsgvo

BGB_PAGE = """<html><body><h1><span class="jnenbez">&#167; 307</span>
<span class="jnentitel">Inhaltskontrolle</span></h1>
<div class="jurAbsatz">(1) Bestimmungen sind unwirksam, wenn sie benachteiligen.</div>
<div class="jurAbsatz">(2) Im Zweifel ist das anzunehmen.</div></body></html>"""
DSGVO_PAGE = """<html><body><div id="art_28"><p class="oj-sti-art">Auftragsverarbeiter</p>
<p class="oj-normal">(1) Erfolgt eine Verarbeitung im Auftrag ...</p></div></body></html>"""


def test_bgb_page_is_parsed_into_a_passage():
    p = parse_bgb("307", BGB_PAGE)
    assert (p["section"], p["title"]) == ("§ 307", "Inhaltskontrolle")
    assert p["text"].count("\n\n") == 1 and p["source_url"].endswith("__307.html")


def test_dsgvo_article_is_parsed_into_a_passage():
    p = parse_dsgvo("28", html.fromstring(DSGVO_PAGE))
    assert (p["section"], p["title"]) == ("Art. 28", "Auftragsverarbeiter")


def test_the_committed_corpus_has_15_passages_with_sources():
    passages = json.loads(OUT.read_text(encoding="utf-8"))["passages"]
    assert len(passages) == 15 and all(p["source_url"].startswith("https://") for p in passages)
