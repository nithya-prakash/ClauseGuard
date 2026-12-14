import pytest

from app.classify import (
    LABELS,
    LORA_DIR,
    NotTrainedError,
    classify_lora,
    classify_tfidf,
    load_tfidf,
    train_tfidf,
)

EXAMPLES = [
    {"text": "Die Haftung ist auf Vorsatz beschränkt.", "clause_type": "LIABILITY"},
    {
        "text": "Der Vertrag kann mit einer Frist von drei Monaten gekündigt werden.",
        "clause_type": "TERMINATION",
    },
    {"text": "Die Vergütung ist innerhalb von 14 Tagen zu zahlen.", "clause_type": "PAYMENT"},
]


def test_tfidf_trains_and_predicts_a_known_label():
    model = train_tfidf(EXAMPLES * 3)
    result = classify_tfidf("Die Rechnung ist sofort zu zahlen.", model)
    assert result.clause_type == "PAYMENT" and 0 < result.confidence <= 1


def test_unknown_labels_are_rejected():
    with pytest.raises(ValueError, match="Unknown"):
        train_tfidf([{"text": "x", "clause_type": "MADE_UP"}])


def test_a_missing_model_says_how_to_train_it(tmp_path):
    with pytest.raises(NotTrainedError, match="train_tfidf"):
        load_tfidf(tmp_path / "missing.joblib")


@pytest.mark.skipif(not LORA_DIR.exists(), reason="run training/train_lora.py first")
def test_the_trained_lora_adapter_predicts_a_valid_label():
    assert classify_lora("Die Haftung für leichte Fahrlässigkeit ist ausgeschlossen.").clause_type in LABELS
