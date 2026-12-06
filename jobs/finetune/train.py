"""Train the scorer (harness/14): `python jobs/finetune/train.py --config jobs/finetune/config/qlora.yaml [--dry-run]`.

`--dry-run` needs no GPU and no ML libraries: it audits the dataset (zero leakage, split by idea, minimum sizes), splits a
validation set out of the TRAINING ideas by idea, estimates the token budget, records the run settings, and prints the plan. A
real run (a free Colab/Kaggle T4 is enough for a 1.5B model with QLoRA) imports torch / transformers / peft / trl, fine-tunes,
merges the adapter into the base weights and appends the run to RUNS.md. Weights are never committed: they are published as a
release asset and imported by `k8s/job-model-import.yaml`, which verifies their SHA-256."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from jobs.finetune import audit_leakage  # noqa: E402
from jobs.finetune.build_dataset import DATA, ROOT, h  # noqa: E402

RUNS = Path(__file__).parent / "RUNS.md"
REQUIRED = ("base_model", "seed", "data", "quantization", "lora", "train", "output")


def load_config(path: Path) -> dict[str, Any]:
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in config]
    if missing:
        raise ValueError(f"config lacks {missing}")
    if str(config["data"]["test"]).endswith("train.jsonl") or config["data"]["test"] == config["data"]["train"]:
        raise ValueError("the test file must differ from the training file")
    return config  # type: ignore[no-any-return]


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def split_validation(
    rows: list[dict[str, Any]], meta: list[dict[str, Any]], share: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validation comes out of the training IDEAS, by idea, so no idea contributes to both training and validation loss."""
    train_meta = [m for m in meta if m["split"] == "train"]
    assert len(train_meta) == len(rows), "meta.jsonl and train.jsonl disagree"
    train, val = [], []
    for row, m in zip(rows, train_meta):
        (val if h(m["idea_id"], "validation") % 100 < share else train).append(row)
    return train, val


def plan(config: dict[str, Any], directory: Path = DATA) -> dict[str, Any]:
    audit = audit_leakage.audit(directory)
    if not audit["passed"]:
        raise SystemExit(f"dataset audit failed, refusing to train: {json.dumps(audit['always_required'])}")
    rows = [json.loads(x) for x in (directory / "train.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    meta = [json.loads(x) for x in (directory / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    train, val = split_validation(rows, meta, int(config["data"]["validation_share_of_train_ideas"]))
    chars = sum(len(m["content"]) for r in train for m in r["messages"])
    t = config["train"]
    steps_per_epoch = max(1, len(train) // (t["per_device_batch_size"] * t["gradient_accumulation_steps"]))
    return {
        "base_model": config["base_model"],
        "seed": config["seed"],
        "train_examples": len(train),
        "validation_examples": len(val),
        "test_examples_held_out": len((directory / "test.jsonl").read_text(encoding="utf-8").splitlines()),
        "approx_training_tokens_per_epoch": chars // 4,
        "optimizer_steps_per_epoch": steps_per_epoch,
        "total_optimizer_steps": steps_per_epoch * t["epochs"],
        "lora": config["lora"],
        "train_settings": t,
        "dataset_sha256": {"train": file_sha256(directory / "train.jsonl"), "test": file_sha256(directory / "test.jsonl")},
        "hand_checked_examples": audit["hand_checked"],
        "audit": audit["always_required"],
    }


def append_run(entry: dict[str, Any], status: str) -> None:
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"\n## Run {stamp}: {status}\n",
        f"- base model: `{entry['base_model']}`, seed {entry['seed']}",
        f"- LoRA rank {entry['lora']['r']}, alpha {entry['lora']['alpha']}, dropout {entry['lora']['dropout']}",
        f"- learning rate {entry['train_settings']['learning_rate']}, epochs {entry['train_settings']['epochs']}, "
        f"batch size {entry['train_settings']['per_device_batch_size']} "
        f"x grad-accum {entry['train_settings']['gradient_accumulation_steps']}",
        f"- examples: {entry['train_examples']} train / {entry['validation_examples']} validation (by idea) / "
        f"{entry['test_examples_held_out']} held-out test",
        f"- dataset sha256: train `{entry['dataset_sha256']['train'][:16]}...`, test `{entry['dataset_sha256']['test'][:16]}...`",
    ]
    RUNS.write_text(RUNS.read_text(encoding="utf-8") + chr(10).join(lines) + chr(10), encoding="utf-8", newline="\n")


def train(config: dict[str, Any], directory: Path = DATA) -> None:  # pragma: no cover - needs a GPU and the ML stack
    import torch
    from datasets import load_dataset
    from peft import LoraConfig, PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, EarlyStoppingCallback
    from trl import SFTConfig, SFTTrainer

    t, q, lora = config["train"], config["quantization"], config["lora"]
    bf16 = torch.cuda.get_device_capability()[0] >= 8  # a T4 (7.5) claims bf16 support but cannot run it
    tokenizer = AutoTokenizer.from_pretrained(config["base_model"])
    model = AutoModelForCausalLM.from_pretrained(
        config["base_model"],
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=q["load_in_4bit"],
            bnb_4bit_quant_type=q["bnb_4bit_quant_type"],
            bnb_4bit_compute_dtype=getattr(torch, q["bnb_4bit_compute_dtype"]) if bf16 else torch.float16,
        ),
        torch_dtype=torch.bfloat16 if bf16 else torch.float16,
        device_map="auto",
    )
    rows = [json.loads(x) for x in (directory / "train.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    meta = [json.loads(x) for x in (directory / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    train_rows, val_rows = split_validation(rows, meta, int(config["data"]["validation_share_of_train_ideas"]))
    out = ROOT / config["output"]["adapter_dir"]
    for name, part in (("train", train_rows), ("val", val_rows)):
        (out.parent / f"{name}.tmp.jsonl").parent.mkdir(parents=True, exist_ok=True)
        (out.parent / f"{name}.tmp.jsonl").write_text("".join(json.dumps(r) + chr(10) for r in part), encoding="utf-8")
    data = load_dataset("json", data_files={"train": str(out.parent / "train.tmp.jsonl"), "validation": str(out.parent / "val.tmp.jsonl")})
    args = SFTConfig(
        output_dir=str(out),
        num_train_epochs=t["epochs"],
        per_device_train_batch_size=t["per_device_batch_size"],
        gradient_accumulation_steps=t["gradient_accumulation_steps"],
        learning_rate=t["learning_rate"],
        lr_scheduler_type=t["lr_scheduler"],
        # a step count, not warmup_ratio: transformers 5 removed the ratio argument
        warmup_steps=int(
            t["warmup_ratio"] * t["epochs"] * len(train_rows) / (t["per_device_batch_size"] * t["gradient_accumulation_steps"])
        ),
        max_length=t["max_seq_length"],
        eval_strategy="steps",
        eval_steps=t["eval_steps"],
        save_strategy="steps",
        save_steps=t["eval_steps"],
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        seed=config["seed"],
        bf16=bf16,
        fp16=not bf16,
        logging_steps=10,
    )
    trainer = SFTTrainer(
        model=model,
        args=args,
        train_dataset=data["train"],
        eval_dataset=data["validation"],
        peft_config=LoraConfig(
            r=lora["r"],
            lora_alpha=lora["alpha"],
            lora_dropout=lora["dropout"],
            target_modules=lora["target_modules"],
            task_type="CAUSAL_LM",
        ),
        processing_class=tokenizer,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=t["early_stopping_patience"])],
    )
    if not bf16:  # trl casts the LoRA weights of a 4-bit model to bf16; the fp16 gradient scaler needs them in fp32
        for p in trainer.model.parameters():
            if p.requires_grad:
                p.data = p.data.float()
    trainer.train()
    trainer.save_model(str(out))
    # merge into a fresh full-precision base: merging into the 4-bit weights would lose precision
    base = AutoModelForCausalLM.from_pretrained(config["base_model"], torch_dtype=torch.float16, device_map="cpu")
    merged = PeftModel.from_pretrained(base, str(out)).merge_and_unload()
    merged.save_pretrained(str(ROOT / config["output"]["merged_dir"]))
    tokenizer.save_pretrained(str(ROOT / config["output"]["merged_dir"]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path(__file__).parent / "config" / "qlora.yaml")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    summary = plan(config)
    print(json.dumps(summary, indent=2))
    if args.dry_run:
        return 0
    train(config)
    append_run(summary, "trained")
    return 0


if __name__ == "__main__":
    sys.exit(main())
