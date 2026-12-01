"""Hand-checking support (harness/14): `python jobs/finetune/review.py queue` writes the review queue, `apply` merges a human-filled
sheet.

The spec needs at least 60 examples checked BY HAND (we target 90, at least 10 per dimension), and evaluation uses exactly those.
Only a person can do that: the draft labels come from the `rules@v1` scorer. The queue is drawn from the TEST split (so checked
examples are never trained on), spread over score levels and dimensions, and each entry shows the idea, the evidence the model
will see, the features and the draft label with its reason. Fill `human_score` (0-5, or `abstain`), set `checked_by` to `ibrahim`
or `salman`, then run `apply`; `build_dataset.py` marks those examples `checked`."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from jobs.finetune.build_dataset import DATA  # noqa: E402
from jobs.finetune.format import DIMENSIONS  # noqa: E402

PER_DIMENSION = 15  # 6 x 15 = 90 queued, at least 60 needed
FIELDS = ["example_id", "dimension", "draft_score", "draft_confidence", "human_score", "human_confidence", "checked_by", "notes"]
CHECKERS = {"ibrahim", "salman"}


def load_test(directory: Path) -> list[dict[str, Any]]:
    """Test-split examples with their metadata (`meta.jsonl` lists train then test, so test rows pair with test metadata by order)."""
    meta = [json.loads(x) for x in (directory / "meta.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    test_meta = [m for m in meta if m["split"] == "test"]
    rows = [json.loads(x) for x in (directory / "test.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(test_meta) == len(rows), "meta.jsonl and test.jsonl disagree"
    return [{"meta": m, "messages": r["messages"]} for m, r in zip(test_meta, rows)]


def pick(examples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """PER_DIMENSION examples per dimension, round-robin over score levels so every level (and abstention) is represented."""
    chosen: list[dict[str, Any]] = []
    for dimension in DIMENSIONS:
        buckets: dict[Any, list[dict[str, Any]]] = defaultdict(list)
        for ex in examples:
            if ex["meta"]["dimension"] == dimension and not ex["meta"]["checked"]:
                buckets[ex["meta"]["level"]].append(ex)
        picked: list[dict[str, Any]] = []
        while len(picked) < PER_DIMENSION and any(buckets.values()):
            for level in sorted(buckets, key=lambda lv: (lv is None, lv)):
                if buckets[level] and len(picked) < PER_DIMENSION:
                    picked.append(buckets[level].pop(0))
        chosen += picked
    return chosen


def write_queue(directory: Path = DATA) -> int:
    chosen = pick(load_test(directory))
    with (directory / "review_sheet.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for ex in chosen:
            answer = json.loads(ex["messages"][2]["content"])
            writer.writerow(
                {
                    "example_id": ex["meta"]["example_id"],
                    "dimension": ex["meta"]["dimension"],
                    "draft_score": "abstain" if answer.get("abstained") else answer["score"],
                    "draft_confidence": answer["confidence"],
                }
            )
    lines = [
        "# Hand-check queue",
        "",
        "Fill `review_sheet.csv`: `human_score` (0-5 or `abstain`), optional `human_confidence`, `checked_by` (`ibrahim` or `salman`).",
        "Then run `python jobs/finetune/review.py apply` and `python jobs/finetune/build_dataset.py`. Judge each score against the rubric",
        "in `rubrics/<dimension>.yaml`,",
        "using ONLY the evidence shown; the draft was produced by the rule baseline and is often wrong at the edges. Need 60 of the "
        + str(len(chosen))
        + ".",
        "",
    ]
    for n, ex in enumerate(chosen, start=1):
        user = ex["messages"][1]["content"]
        answer = json.loads(ex["messages"][2]["content"])
        lines += [
            f"## {n}. `{ex['meta']['example_id']}` ({ex['meta']['dimension']}, {ex['meta']['rubric_version']})",
            "",
            f"```\n{user}\n```",
            f"Draft: **{'abstain' if answer.get('abstained') else answer['score']}** (confidence {answer['confidence']})",
            f"Reason: {answer['reason']}",
            "",
        ]
    (directory / "review_queue.md").write_text(chr(10).join(lines), encoding="utf-8", newline="\n")
    return len(chosen)


def apply_sheet(directory: Path = DATA) -> int:
    out = []
    with (directory / "review_sheet.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            score = row["human_score"].strip().lower()
            checker = row["checked_by"].strip().lower()
            if not score:
                continue
            if checker not in CHECKERS:
                raise SystemExit(f"{row['example_id']}: checked_by must be one of {sorted(CHECKERS)}, got {checker!r}")
            record: dict[str, Any] = {
                "example_id": row["example_id"],
                "checked_by": checker,
                "score": None if score == "abstain" else float(score),
            }
            if score != "abstain" and not 0 <= record["score"] <= 5:
                raise SystemExit(f"{row['example_id']}: human_score must be within 0-5")
            if row["human_confidence"].strip():
                record["confidence"] = float(row["human_confidence"])
            out.append(record)
    (directory / "checked.jsonl").write_text("".join(json.dumps(r) + chr(10) for r in out), encoding="utf-8", newline="\n")
    return len(out)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["queue", "apply"])
    args = parser.parse_args()
    count = write_queue() if args.action == "queue" else apply_sheet()
    print(json.dumps({"action": args.action, "examples": count}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
