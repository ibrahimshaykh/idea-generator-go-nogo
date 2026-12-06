"""Inter-annotator agreement and merge for the labelled set (harness/19). Usage: python jobs/evaluation/labelled_tools.py agreement|merge"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

LABELS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
DIR = Path(__file__).resolve().parents[2] / "eval" / "labelled"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def cohen_kappa(a: list[str], b: list[str]) -> float:
    """Cohen's kappa for two raters over the four verdicts; 1.0 when both always agree."""
    n = len(a)
    if n == 0 or n != len(b):
        raise ValueError("Both raters need the same non-empty list of ideas")
    observed = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in LABELS) / (n * n)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def load_labels(directory: Path, name: str) -> dict[str, dict]:
    rows = {r["idea_id"]: r for r in read_jsonl(directory / f"labels_{name}.jsonl")}
    bad = [i for i, r in rows.items() if r.get("human_verdict") not in LABELS]
    if bad:
        raise ValueError(f"{name}: invalid or missing verdict for {bad[:5]}")
    return rows


def agreement(directory: Path = DIR) -> dict:
    ibr, sal = load_labels(directory, "ibrahim"), load_labels(directory, "salman")
    ids = sorted(set(ibr) & set(sal))
    a, b = [ibr[i]["human_verdict"] for i in ids], [sal[i]["human_verdict"] for i in ids]
    return {
        "n": len(ids),
        "raw_agreement": sum(x == y for x, y in zip(a, b)) / len(ids),
        "kappa": cohen_kappa(a, b),
        "disagreements": [{"idea_id": i, "ibrahim": x, "salman": y} for i, x, y in zip(ids, a, b) if x != y],
    }


def merge(directory: Path = DIR) -> int:
    ideas = {r["idea_id"]: r for r in read_jsonl(directory / "ideas.jsonl")}
    ibr, sal = load_labels(directory, "ibrahim"), load_labels(directory, "salman")
    res_path = directory / "resolutions.jsonl"
    resolved = {r["idea_id"]: r for r in read_jsonl(res_path)} if res_path.exists() else {}
    out = []
    for idea_id, idea in sorted(ideas.items()):
        x, y = ibr[idea_id]["human_verdict"], sal[idea_id]["human_verdict"]
        if x == y:
            verdict, by, note = x, "agreed", ""
        elif idea_id in resolved and resolved[idea_id]["human_verdict"] in LABELS:
            verdict, by, note = resolved[idea_id]["human_verdict"], "joint", resolved[idea_id].get("resolution_note", "")
        else:
            raise SystemExit(f"{idea_id}: disagreement ({x} vs {y}) has no resolution in resolutions.jsonl")
        out.append(
            {
                "idea_id": idea_id,
                "idea": idea["idea"],
                "profile": idea["profile"],
                "human_verdict": verdict,
                "human_notes": ibr[idea_id].get("human_notes", ""),
                "labelled_by": {"ibrahim": x, "salman": y},
                "resolved_by": by,
                "resolution_note": note,
            }
        )
    (directory / "labelled.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8", newline="\n"
    )
    return len(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["agreement", "merge"])
    args = parser.parse_args()
    print(json.dumps(agreement() if args.action == "agreement" else {"merged": merge()}, indent=2))
