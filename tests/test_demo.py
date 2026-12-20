import pytest

pytest.importorskip("gradio")

from app import demo  # noqa: E402


def test_examples_come_from_the_labeled_dataset():
    assert len(demo.examples()) == len(demo.EXAMPLE_IDS)


def test_empty_input_asks_for_a_clause():
    assert demo.screen("   ") == ("", [], "Paste a clause first.")
