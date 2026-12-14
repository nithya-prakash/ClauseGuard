from app.retrieval import (
    MIN_ADJUSTED_SCORE,
    adjusted_score,
    bm25_search,
    evidence_is_sufficient,
    fuse,
    key,
    search,
    tokenize,
)
from app.schemas import Passage

from .conftest import passage


def scored(*scores: float) -> list[Passage]:
    return [passage("§ 307").model_copy(update={"score": s}) for s in scores]


def test_tokenize_keeps_umlauts_and_drops_punctuation():
    assert tokenize("Kündigung, fristlos! § 314") == ["kündigung", "fristlos"]


def test_bm25_finds_the_passage_with_the_words():
    assert key(bm25_search("Auftragsverarbeiter Weisung Verantwortlichen")[0]) == "DSGVO:Art. 28"


def test_rrf_rewards_passages_found_by_both_searches():
    a, b, c = passage("§ 307"), passage("§ 309"), passage("§ 314")
    fused = fuse([[a, b, c], [a, c]])
    assert [key(p) for p in fused] == ["BGB:§ 307", "BGB:§ 314", "BGB:§ 309"]


def test_no_evidence_is_never_sufficient():
    assert adjusted_score([], 100) is None
    assert not evidence_is_sufficient([], 100)


def test_a_longer_clause_needs_a_higher_score():
    evidence = scored(2.0, 2.0)
    assert adjusted_score(evidence, 1000) < adjusted_score(evidence, 50)


def test_a_clear_winner_counts_more_than_a_near_tie():
    assert adjusted_score(scored(2.0, -3.0), 200) > adjusted_score(scored(2.0, 1.9), 200)


def test_the_gate_threshold_is_where_the_decision_flips():
    evidence = scored(MIN_ADJUSTED_SCORE + 0.01)
    assert evidence_is_sufficient(evidence, 1)
    assert not evidence_is_sufficient(scored(MIN_ADJUSTED_SCORE - 0.01), 1)


def test_relevant_clause_finds_its_law_and_passes_the_gate():
    clause = (
        "Der Auftragnehmer verarbeitet personenbezogene Daten ausschließlich auf dokumentierte "
        "Weisung des Auftraggebers als Auftragsverarbeiter."
    )
    evidence = search(clause)
    assert key(evidence[0]) == "DSGVO:Art. 28"
    assert evidence_is_sufficient(evidence, len(clause))


def test_off_topic_clause_is_blocked_by_the_gate():
    clause = "Die Parteien vereinbaren, dass das Logo des Kunden auf der Website in Blau erscheint."
    assert not evidence_is_sufficient(search(clause), len(clause))
