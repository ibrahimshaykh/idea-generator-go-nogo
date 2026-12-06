"""Score every labelled idea through M9 (validators) and write the verdict request bodies that tune_thresholds.py replays.

Needs validators (set VALIDATORS_URL to its base URL) running with kb and scorer behind it.
Run: python jobs/evaluation/score_labelled.py [--ideas eval/labelled/ideas.jsonl] [--out eval/results/tuning/scores.json]
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def post(url: str, body: dict) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as response:  # noqa: S310 (operator-supplied service URL)
        return json.loads(response.read())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ideas", type=Path, default=ROOT / "eval" / "labelled" / "ideas.jsonl")
    parser.add_argument("--out", type=Path, default=ROOT / "eval" / "results" / "tuning" / "scores.json")
    args = parser.parse_args()
    base = os.environ["VALIDATORS_URL"].rstrip("/")
    bodies = {}
    for line in args.ideas.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        payload = {
            "idea": {"title": row["idea"][:80], "text": row["idea"]},
            "profile": row["profile"],
            "run_id": row["idea_id"],
        }
        validated = post(f"{base}/validate-idea", payload)
        bodies[row["idea_id"]] = {
            "idea_id": row["idea_id"], "version": 1, "run_id": row["idea_id"], "profile": row["profile"],
            "scores": validated["scores"], "gate_inputs": validated["gate_inputs"], "objections": [],
        }
        print(row["idea_id"], validated["gate_inputs"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(bodies), encoding="utf-8")
    print(f"wrote {len(bodies)} bodies to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
