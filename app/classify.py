"""Clause-type classifiers: a TF-IDF + logistic regression baseline (the default) and a
LoRA-tuned multilingual DistilBERT. Both are trained by the scripts in training/."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.config import ROOT
from app.schemas import Classification

LABELS = [
    "LIABILITY",
    "TERMINATION",
    "PAYMENT",
    "DATA_PROCESSING",
    "CONFIDENTIALITY",
    "NON_COMPETE",
    "INTELLECTUAL_PROPERTY",
    "WARRANTY",
    "GENERAL_TERMS",
    "OTHER",
]
TFIDF_PATH = ROOT / "training" / "models" / "baseline_classifier.joblib"
LORA_DIR = ROOT / "training" / "adapter" / "clause_classifier"
LORA_CONFIG = ROOT / "training" / "configs" / "lora_classifier.json"


class NotTrainedError(RuntimeError):
    pass


def train_tfidf(examples: list[dict[str, str]]) -> Pipeline:
    labels = [ex["clause_type"] for ex in examples]
    if unknown := set(labels) - set(LABELS):
        raise ValueError(f"Unknown labels: {unknown}")
    pipeline = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
            ("clf", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42)),
        ]
    )
    return pipeline.fit([ex["text"] for ex in examples], labels)


@lru_cache
def load_tfidf(path: Path = TFIDF_PATH) -> Pipeline:
    if not path.exists():
        raise NotTrainedError(f"No classifier at {path}. Run training/train_tfidf.py first.")
    model: Pipeline = joblib.load(path)
    return model


def classify_tfidf(text: str, model: Pipeline | None = None) -> Classification:
    model = model or load_tfidf()
    probs = model.predict_proba([text])[0]
    best = int(probs.argmax())
    return Classification(
        clause_type=str(model.classes_[best]),
        confidence=round(float(probs[best]), 4),
        model="tfidf-logreg",
    )


def lora_config() -> dict[str, Any]:
    config: dict[str, Any] = json.loads(LORA_CONFIG.read_text(encoding="utf-8"))
    return config


def base_model() -> Any:
    from transformers import AutoModelForSequenceClassification

    return AutoModelForSequenceClassification.from_pretrained(
        lora_config()["base_model"],
        num_labels=len(LABELS),
        id2label=dict(enumerate(LABELS)),
        label2id={label: i for i, label in enumerate(LABELS)},
    )


def device() -> Any:
    import torch

    return torch.device("mps" if torch.backends.mps.is_available() else "cpu")


@lru_cache
def load_lora() -> tuple[Any, Any]:
    from peft import PeftModel
    from transformers import AutoTokenizer

    if not LORA_DIR.exists():
        raise NotTrainedError(f"No adapter at {LORA_DIR}. Run training/train_lora.py first.")
    model = PeftModel.from_pretrained(base_model(), str(LORA_DIR)).to(device()).eval()
    return model, AutoTokenizer.from_pretrained(lora_config()["base_model"])


def classify_lora(text: str) -> Classification:
    import torch

    model, tokenizer = load_lora()
    inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=128).to(device())
    with torch.no_grad():
        probs = torch.softmax(model(**inputs).logits, dim=-1)[0]
    best = int(probs.argmax())
    return Classification(
        clause_type=LABELS[best], confidence=round(float(probs[best]), 4), model="lora-distilbert"
    )


def classify(text: str, kind: str = "tfidf") -> Classification:
    return classify_lora(text) if kind == "lora" else classify_tfidf(text)
