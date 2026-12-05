"""Base vs fine-tuned vs hosted comparison (Guide 6.3, harness/14): `python eval/finetune/evaluate.py --backend rules|hosted|local
[--checked-only]`.

Every backend answers the SAME prompts (the held-out test split) and is scored on: MAE against the human label, share within 1
point, valid-JSON rate, share of cited evidence ids that were really supplied, latency p50/p95 and cost per score. `--checked-
only` restricts to the hand-checked examples (the spec evaluates on exactly those); without it the draft labels are used and the
output says so, because agreement with a rule-derived draft is not agreement with a human. The `rules` backend (the `rules@v1`
baseline) always runs; `local` (the fine-tuned model) and `hosted` need their weights or key and report "not run" without them."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from jobs.finetune import loaders  # noqa: E402
from jobs.finetune.build_dataset import DATA  # noqa: E402

HERE = Path(__file__).parent
FEATURE = re.compile(r'(\w+)=(null|true|false|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?|"[^"]*")')
ID = re.compile(r"card_[0-9a-f]+#c\d+")
Generate = Callable[[list[dict[str, str]]], str]


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = q * (len(ordered) - 1)
    low, high = int(position), min(int(position) + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def rules_generator() -> Generate:
    """The rule baseline answering the same prompt a model sees: it parses FEATURES and EVIDENCE back out of the text."""
    loaders.load("m10")
    from m10 import rules

    def generate(messages: list[dict[str, str]]) -> str:
        dimension = messages[0]["content"].split("on ", 1)[1].split(" using", 1)[0]
        user = messages[1]["content"]
        features = (
            {k: json.loads(v) for k, v in FEATURE.findall(user.split(" FEATURES: ", 1)[1].split(" EVIDENCE: ", 1)[0])}
            if " FEATURES: " in user
            else {}
        )
        out = rules.score(dimension, features, ID.findall(user))
        keys = ("score", "confidence", "evidence_ids", "reason", "abstained")
        return json.dumps({k: out[k] for k in keys if k in out and not (k == "abstained" and not out[k])}, separators=(", ", ": "))

    return generate


def hosted_generator() -> Generate | None:
    key, model = os.environ.get("HOSTED_API_KEY", ""), os.environ.get("HOSTED_MODEL_NAME", "")
    if not (key and model):
        return None
    loaders.load("m10")
    from m10.backends import HostedBackend

    return HostedBackend(model, key).generate


def local_generator(path: str) -> Generate | None:
    if not path or not Path(path).exists():
        return None
    loaders.load("m10")
    from m10.backends import LocalBackend

    return LocalBackend(path).generate


def evaluate(generate: Generate, examples: list[dict[str, Any]], cost_per_call: float = 0.0) -> dict[str, Any]:
    loaders.load("m10")
    from m10.validate import parse_and_validate

    errors: list[float] = []
    latencies: list[float] = []
    valid = real_ids = cited = abstain_ok = abstain_total = 0
    for ex in examples:
        messages = ex["messages"]
        truth = json.loads(messages[2]["content"])
        supplied = set(ID.findall(messages[1]["content"]))
        started = time.perf_counter()
        try:
            raw = generate(messages[:2])
        except Exception:  # noqa: BLE001 (a backend failure counts as an invalid answer, never a crash)
            raw = ""
        latencies.append((time.perf_counter() - started) * 1000)
        answer, _ = parse_and_validate(raw, supplied)
        if answer is not None:
            valid += 1
        try:
            loose = json.loads(raw)
            ids = loose.get("evidence_ids", []) if isinstance(loose, dict) else []
        except ValueError:
            loose, ids = None, []
        cited += len(ids)
        real_ids += sum(1 for i in ids if i in supplied)
        if truth.get("abstained"):
            abstain_total += 1
            abstain_ok += 1 if answer is not None and answer.get("abstained") else 0
        elif answer is not None and not answer.get("abstained"):
            errors.append(abs(float(answer["score"]) - float(truth["score"])))
    n = len(examples)
    return {
        "examples": n,
        "scored": len(errors),
        "mae": round(sum(errors) / len(errors), 4) if errors else None,
        "within_1": round(sum(1 for e in errors if e <= 1) / len(errors), 4) if errors else None,
        "valid_json_rate": round(valid / n, 4) if n else None,
        "real_evidence_id_share": round(real_ids / cited, 4) if cited else None,
        "abstention_agreement": round(abstain_ok / abstain_total, 4) if abstain_total else None,
        "latency_ms_p50": round(median(latencies), 2) if latencies else None,
        "latency_ms_p95": round(percentile(latencies, 0.95), 2) if latencies else None,
        "cost_usd_per_score": cost_per_call,
    }


def load_examples(checked_only: bool) -> list[dict[str, Any]]:
    meta = [json.loads(x) for x in (DATA / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    test_meta = [m for m in meta if m["split"] == "test"]
    rows = [json.loads(x) for x in (DATA / "test.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(test_meta) == len(rows)
    return [r for m, r in zip(test_meta, rows) if m["checked"] or not checked_only]


def fmt(value: Any) -> str:
    return "not run" if value is None else str(value)


def render(results: dict[str, dict[str, Any] | None], basis: str, checked: int) -> str:
    rows = [
        ("Agreement with the label: MAE (lower is better)", "mae"),
        ("Share within 1 point", "within_1"),
        ("Valid-JSON rate", "valid_json_rate"),
        ("Share of cited evidence ids that were supplied", "real_evidence_id_share"),
        ("Abstention agreement", "abstention_agreement"),
        ("Latency p50 (ms)", "latency_ms_p50"),
        ("Latency p95 (ms)", "latency_ms_p95"),
        ("Cost per score (USD)", "cost_usd_per_score"),
    ]
    names = list(results)
    lines = [
        "# Scorer comparison (generated by `eval/finetune/evaluate.py`: do not edit by hand)",
        "",
        f"**Basis:** {basis}. Hand-checked examples in the dataset: **{checked}** (the spec evaluates on at least 60).",
        "",
        "| Metric | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(names),
    ]
    for label, key in rows:
        cells = ["not run" if not results[n] else "n/a" if results[n][key] is None else str(results[n][key]) for n in names]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines += [
        "",
        "`rules@v1` is the deterministic baseline. **not run** means the backend was not available (base and fine-tuned need a GPU",
        "session, see `jobs/finetune/RUNS.md`; hosted needs `HOSTED_API_KEY` and `HOSTED_MODEL_NAME`). **n/a** means the backend ran",
        "but gave no answer the metric could use. Cases where fine-tuning did not help are in `eval/finetune/error_analysis.md`.",
        "",
    ]
    return chr(10).join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checked-only", action="store_true")
    parser.add_argument("--local-model", default=os.environ.get("MODEL_PATH", ""))
    parser.add_argument("--out", type=Path, default=HERE / "RESULTS.md")
    args = parser.parse_args()
    examples = load_examples(args.checked_only)
    checked_total = sum(1 for x in (DATA / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip() and json.loads(x)["checked"])
    if args.checked_only and not examples:
        print("no hand-checked examples yet: the spec requires at least 60 (see jobs/finetune/data/review_queue.md)", file=sys.stderr)
        return 1
    basis = (
        f"{len(examples)} held-out test examples, labels = human-checked"
        if args.checked_only
        else f"{len(examples)} held-out test examples, labels = DRAFT labels from `rules@v1` "
        "(not human-checked, so the rule baseline agrees with itself by construction)"
    )
    hosted, local = hosted_generator(), local_generator(args.local_model)
    results: dict[str, dict[str, Any] | None] = {
        "rules@v1": evaluate(rules_generator(), examples),
        "base model": None,
        "fine-tuned": evaluate(local, examples) if local else None,
        "hosted": evaluate(hosted, examples) if hosted else None,
    }
    args.out.write_text(render(results, basis, checked_total), encoding="utf-8", newline="\n")
    print(json.dumps({k: (v and {m: v[m] for m in ("mae", "valid_json_rate")}) for k, v in results.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
