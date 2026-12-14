"""Fine-tunes multilingual DistilBERT with LoRA (rank 8 on the attention's query and value
projections) on the train split. Seeded; about a minute on an Apple-silicon Mac.

    python training/train_lora.py
"""

import json
import sys
from pathlib import Path

import torch
from peft import LoraConfig, TaskType, get_peft_model
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.classify import LABELS, LORA_DIR, base_model, device, lora_config  # noqa: E402

DATA = ROOT / "training" / "datasets" / "clause_classification"


def batches(examples: list[dict], tokenizer, size: int, generator=None):  # noqa: ANN001, ANN201
    order = torch.randperm(len(examples), generator=generator) if generator else range(len(examples))
    idx = list(order)
    for start in range(0, len(idx), size):
        chunk = [examples[int(i)] for i in idx[start : start + size]]
        enc = tokenizer(
            [ex["text"] for ex in chunk],
            truncation=True,
            padding="max_length",
            max_length=lora_config()["max_seq_length"],
            return_tensors="pt",
        )
        enc["labels"] = torch.tensor([LABELS.index(ex["clause_type"]) for ex in chunk])
        yield {k: v.to(device()) for k, v in enc.items()}


def main() -> None:
    cfg = lora_config()
    train_cfg = cfg["training"]
    torch.manual_seed(train_cfg["seed"])
    tokenizer = AutoTokenizer.from_pretrained(cfg["base_model"])
    lora = LoraConfig(
        task_type=TaskType.SEQ_CLS,
        r=cfg["lora"]["r"],
        lora_alpha=cfg["lora"]["alpha"],
        lora_dropout=cfg["lora"]["dropout"],
        target_modules=cfg["lora"]["target_modules"],
    )
    model = get_peft_model(base_model(), lora).to(device())
    train = json.loads((DATA / "train.json").read_text(encoding="utf-8"))
    val = json.loads((DATA / "val.json").read_text(encoding="utf-8"))
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad],
        lr=train_cfg["learning_rate"],
        weight_decay=train_cfg["weight_decay"],
    )
    shuffle = torch.Generator().manual_seed(train_cfg["seed"])
    for epoch in range(1, train_cfg["epochs"] + 1):
        model.train()
        for batch in batches(train, tokenizer, train_cfg["batch_size"], shuffle):
            optimizer.zero_grad()
            model(**batch).loss.backward()
            optimizer.step()
        model.eval()
        correct = 0
        with torch.no_grad():
            for batch in batches(val, tokenizer, train_cfg["batch_size"]):
                correct += int((model(**batch).logits.argmax(-1) == batch["labels"]).sum())
        print(f"epoch {epoch}: val accuracy {correct / len(val):.2f}")
    model.save_pretrained(str(LORA_DIR))
    print(f"Saved the adapter to {LORA_DIR}")


if __name__ == "__main__":
    main()
