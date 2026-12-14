"""Splits the 120 labeled clauses into train/val/test, with no randomness: for each class, the
first 2 examples go to test, the next 2 to val, the rest to train.

    python training/prepare_dataset.py
"""

import json
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "datasets" / "clause_classification"


def split(examples: list[dict]) -> dict[str, list[dict]]:
    by_class: dict[str, list[dict]] = defaultdict(list)
    for ex in examples:
        by_class[ex["clause_type"]].append(ex)
    out: dict[str, list[dict]] = {"train": [], "val": [], "test": []}
    for label in sorted(by_class):
        items = by_class[label]
        out["test"] += items[:2]
        out["val"] += items[2:4]
        out["train"] += items[4:]
    return out


if __name__ == "__main__":
    examples = json.loads((DATA / "dataset.json").read_text(encoding="utf-8"))["examples"]
    for name, part in split(examples).items():
        (DATA / f"{name}.json").write_text(json.dumps(part, indent=2, ensure_ascii=False), "utf-8")
        print(f"{name}: {len(part)}")
