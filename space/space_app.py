"""Entry point on Hugging Face Spaces: trains the TF-IDF classifier (seconds) if it is
missing, loads both models with one example clause, then starts the demo. The Space only
shows as running once the first visitor can get an answer straight away."""

import subprocess
import sys

from app.classify import TFIDF_PATH

if not TFIDF_PATH.exists():
    subprocess.run([sys.executable, "training/train_tfidf.py"], check=True)

from app.demo import build, examples, screen  # noqa: E402

screen(examples()[0])
build().launch()
