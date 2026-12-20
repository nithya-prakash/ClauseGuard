#!/usr/bin/env bash
# Publishes the Gradio demo (app/demo.py) as a Hugging Face Space:
#   ./space/deploy.sh <hf-user>/ClauseGuard
# Needs `hf auth login`. Only the code and data the demo uses are uploaded.
set -euo pipefail
cd "$(dirname "$0")/.."
stage=$(mktemp -d)
mkdir -p "$stage/legal_corpus" "$stage/training" "$stage/data/benchmark/evidence_sufficiency"
cp space/README.md space/requirements.txt space/space_app.py "$stage/"
cp -R app "$stage/app"
cp -R legal_corpus/metadata "$stage/legal_corpus/"
cp training/train_tfidf.py "$stage/training/"
cp -R training/datasets "$stage/training/"
cp data/benchmark/evidence_sufficiency/dataset.json "$stage/data/benchmark/evidence_sufficiency/"
find "$stage" -name __pycache__ -prune -exec rm -rf {} +
if [ "${DRY_RUN:-}" = 1 ]; then echo "$stage"; exit 0; fi
hf repo create "$1" --repo-type space --space-sdk gradio --exist-ok
hf upload "$1" "$stage" . --repo-type space --commit-message "Update the demo"
