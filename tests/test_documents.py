import json
import zipfile
from pathlib import Path

import pytest

from app import documents
from app.documents import DocumentError, read_clauses, split_clauses

DATA = Path(__file__).resolve().parents[1] / "data" / "benchmark" / "segmentation"
TRUTH = json.loads((DATA / "ground_truth.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["sample_contract_de.pdf", "sample_contract_de.docx"])
def test_clauses_match_the_ground_truth(name):
    clauses = read_clauses(DATA / name)
    assert [c.section for c in clauses] == [c["section"] for c in TRUTH["clauses"]]
    assert [c.heading for c in clauses] == [c["heading"] for c in TRUTH["clauses"]]


def test_pdf_clauses_know_their_page_and_docx_has_none():
    pdf, docx = read_clauses(DATA / "sample_contract_de.pdf"), read_clauses(DATA / "sample_contract_de.docx")
    assert pdf[0].page == 1 and pdf[-1].page == 2
    assert all(c.page is None for c in docx)


def test_contract_without_numbered_headings_is_split_into_paragraphs():
    clauses = split_clauses("Erster Absatz ohne Nummer.\n\nZweiter Absatz.\n", None)
    assert [c.text for c in clauses] == ["Erster Absatz ohne Nummer.", "Zweiter Absatz."]
    assert clauses[0].section is None


def test_a_wrapped_line_starting_with_a_quantity_is_not_a_new_clause():
    text = "§ 3 Zahlung\nDer Preis ist fällig zu\n50 Prozent innerhalb von zehn Tagen.\n3.1 Verzug\nText.\n"
    assert [c.section for c in split_clauses(text, None)] == ["§ 3", "3.1"]


def test_running_headers_and_footers_are_removed():
    pages = [f"Vertrag ACME GmbH\n§ {i} Titel\nText {i}.\nSeite {i}" for i in range(1, 4)]
    text, _ = documents.join_pages(pages)
    assert "Vertrag ACME GmbH" not in text and "§ 2 Titel" in text


def test_unsupported_file_type_is_rejected(tmp_path):
    (tmp_path / "x.txt").write_text("hello")
    with pytest.raises(DocumentError, match="Unsupported"):
        read_clauses(tmp_path / "x.txt")


@pytest.mark.parametrize("name", ["broken.pdf", "broken.docx"])
def test_a_broken_file_gives_a_clean_error(tmp_path, name):
    (tmp_path / name).write_bytes(b"not really a document")
    with pytest.raises(DocumentError, match="Could not read"):
        read_clauses(tmp_path / name)


def test_a_docx_that_expands_suspiciously_is_rejected(tmp_path):
    path = tmp_path / "bomb.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "0" * 2_000_000)
    with pytest.raises(DocumentError, match="suspicious"):
        read_clauses(path)


def test_a_pdf_without_text_is_reported_as_scanned(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "MIN_CHARS_PER_PAGE", 10_000)
    with pytest.raises(DocumentError, match="scanned"):
        read_clauses(DATA / "sample_contract_de.pdf")
