"""Leakage and spec audit (harness/14, Tier-3): `python jobs/finetune/audit_leakage.py`. Exit 1 if anything fails.

Checks: no idea in both splits, no idea (or idea text) from `eval/labelled/` in either split, the minimum sizes (300 examples,
40 per dimension, 60 checked, 10 % abstentions) and that every cited evidence id appears in its own prompt. The "checked" check is
reported separately because it needs a human; everything else must always pass.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from jobs.finetune.build_dataset import DATA, labelled_sets, norm  # noqa: E402
from jobs.finetune.format import DIMENSIONS  # noqa: E402

ID = re.compile(r"card_[0-9a-f]+#c\d+")


def read(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def audit(directory: Path = DATA) -> dict[str, Any]:
    meta = read(directory / "meta.jsonl")
    train, test = read(directory / "train.jsonl"), read(directory / "test.jsonl")
    ids_by_split = {s: {m["idea_id"] for m in meta if m["split"] == s} for s in ("train", "test")}
    labelled_ids, labelled_texts = labelled_sets()
    all_ideas = ids_by_split["train"] | ids_by_split["test"]
    bad_citations = 0
    for row in train + test:
        user = row["messages"][1]["content"]
        answer = json.loads(row["messages"][2]["content"])
        if not set(answer.get("evidence_ids", [])) <= set(ID.findall(user)):
            bad_citations += 1
    leaked_texts = sum(
        1
        for row in train + test
        if norm(row["messages"][1]["content"].split(" FEATURES: ")[0].split(" EVIDENCE: ")[0].removeprefix("IDEA: ")) in labelled_texts
    )
    per_dim = {d: sum(1 for m in meta if m["dimension"] == d) for d in DIMENSIONS}
    checked = sum(1 for m in meta if m["checked"])
    abstain_share = sum(1 for m in meta if m["abstained"]) / len(meta)
    always = {
        "ideas_in_both_splits": len(ids_by_split["train"] & ids_by_split["test"]),
        "labelled_ideas_in_dataset": len(all_ideas & labelled_ids),
        "labelled_texts_in_dataset": leaked_texts,
        "examples_ge_300": len(meta) >= 300,
        "each_dimension_ge_40": all(n >= 40 for n in per_dim.values()),
        "abstentions_ge_10_percent": abstain_share >= 0.10,
        "cited_ids_missing_from_prompt": bad_citations,
        "rows_match_meta": len(train) + len(test) == len(meta),
    }
    passed = (
        always["ideas_in_both_splits"] == 0
        and always["labelled_ideas_in_dataset"] == 0
        and always["labelled_texts_in_dataset"] == 0
        and all(always[k] for k in ("examples_ge_300", "each_dimension_ge_40", "abstentions_ge_10_percent", "rows_match_meta"))
        and always["cited_ids_missing_from_prompt"] == 0
    )
    return {
        "always_required": always,
        "passed": passed,
        "hand_checked": checked,
        "hand_checked_required": 60,
        "hand_check_done": checked >= 60,
    }


def main() -> int:
    report = audit()
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] and report["hand_check_done"] else 1


if __name__ == "__main__":
    sys.exit(main())
