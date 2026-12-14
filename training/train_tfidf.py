"""Trains the TF-IDF + logistic regression classifier on the train split.

python training/train_tfidf.py
"""

import json
import sys
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.classify import TFIDF_PATH, train_tfidf  # noqa: E402

if __name__ == "__main__":
    data = ROOT / "training" / "datasets" / "clause_classification"
    train = json.loads((data / "train.json").read_text(encoding="utf-8"))
    TFIDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(train_tfidf(train), TFIDF_PATH)
    print(f"Trained on {len(train)} clauses, saved to {TFIDF_PATH}")
