"""Entry point on Hugging Face Spaces: trains the TF-IDF classifier (seconds) if it is
missing, then starts the demo."""

import subprocess
import sys

from app.classify import TFIDF_PATH

if not TFIDF_PATH.exists():
    subprocess.run([sys.executable, "training/train_tfidf.py"], check=True)

from app.demo import build  # noqa: E402

build().launch()
