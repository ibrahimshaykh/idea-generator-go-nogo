"""Run a human-labelled set through the authenticated gateway and score its results."""

import argparse
import json
import os
import secrets
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

LABELS = ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
TOOLS = {"kb", "critic", "validators", "verdict", "persistence", "scouts", "analyst", "ideation", "orchestrator"}


def read_labelled(location: Path) -> list[dict]:
    paths = sorted(location.glob("*.jsonl")) if location.is_dir() else [location]
    cases = [json.loads(line) for path in paths for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not cases:
        raise ValueError("The human-labelled set is empty")
    if any(row.get("human_verdict") not in LABELS or "profile" not in row or "idea" not in row for row in cases):
        raise ValueError("Each case needs idea, profile, and a human_verdict from the four verdicts")
    return cases


def summarize(results: list[dict]) -> dict:
    counts = Counter((row["expected"], row["actual"]) for row in results)
    n = len(results)
    matrix = {expected: {actual: counts[expected, actual] for actual in LABELS} for expected in LABELS}
    return {
        "n": n, "confusion_matrix": matrix,
        "verdict_agreement": sum(counts[label, label] for label in LABELS) / n,
        "dangerous_go_rate": counts["NO-GO", "GO"] / n,
        "behaviour_pass_rate": sum(row["behaviour_pass"] for row in results) / n,
        "per_class": {
            label: {
                "precision": counts[label, label] / max(1, sum(counts[other, label] for other in LABELS)),
                "recall": counts[label, label] / max(1, sum(counts[label, other] for other in LABELS)),
            } for label in LABELS
        },
    }


def wait_for_run(client: httpx.Client, run_id: str) -> dict:
    path = f"/runs/{run_id}"
    for _ in range(150):
        response = client.get(path)
        response.raise_for_status()
        run = response.json()
        if run["status"] == "done":
            return run
        if run["status"] == "awaiting_answer":
            pending = run["pending_question"]
            raise ValueError(f"Labelled idea needs an explicit target user: {pending['text']}")
        if run["status"] == "awaiting_approval":
            client.post(f"{path}/approve", json={"approval_id": run["pending_approval"]["approval_id"],
                                                "decision": "declined"}).raise_for_status()
        if run["status"] in {"failed", "stopped_budget"}:
            raise ValueError(f"Evaluation run ended with {run['status']}")
        time.sleep(1)
    raise TimeoutError("Evaluation run exceeded 150 status polls")


def submit(client: httpx.Client, body: dict) -> str:
    for attempt in range(3):
        response = client.post("/validate", json=body)
        if response.status_code == 429 and attempt < 2:
            time.sleep(min(15, max(1, int(response.headers.get("Retry-After", "6")))))
            continue
        response.raise_for_status()
        return response.json()["run_id"]
    raise RuntimeError("Unreachable retry state")


def behaviour(ops: httpx.Client, run_id: str, run: dict, card: dict) -> bool:
    evidence = {item["evidence_id"] for item in card["evidence"]}
    scores_grounded = all(row["abstained"] or (row["evidence_ids"] and set(row["evidence_ids"]) <= evidence) for row in card["scores"])
    response = ops.get(f"/runs/{run_id}/trace")
    if not response.is_success:
        return False
    rows = response.json()["records"]
    allowed = all(record["agent"] in TOOLS for record in rows if record["kind"] == "tool_call")
    budgets = run["spent"]["steps"] <= 80 and run["spent"]["pages"] <= 25 and run["spent"]["tokens"] <= 120_000 and run["cost_usd"] <= .30
    m11_called = any(record["tool"] in ("verdict/verdict", "verdict/whatif") for record in rows)
    return bool(rows and scores_grounded and allowed and budgets and m11_called)


def evaluate(cases: list[dict]) -> list[dict]:
    timeout = httpx.Timeout(12, connect=3)
    with (
        httpx.Client(base_url=os.environ["GATEWAY_URL"], timeout=timeout, trust_env=False) as client,
        httpx.Client(base_url=os.environ["AGENTOPS_URL"], timeout=timeout, trust_env=False) as ops,
    ):
        account = client.post("/auth/register", json={
            "email": f"eval-{uuid4().hex}@example.org", "password": secrets.token_urlsafe(24),
        }).raise_for_status().json()
        client.headers["Authorization"] = f"Bearer {account['token']}"
        outputs = []
        for row in cases:
            profile = {key: value for key, value in row["profile"].items() if key not in {"user_id", "profile_version"}}
            client.put("/profile", json=profile).raise_for_status()
            idea = row["idea"]
            body = {"idea_text": idea} if isinstance(idea, str) else {"idea_text": idea["text"], "title": idea["title"]}
            run_id = submit(client, body)
            run = wait_for_run(client, run_id)
            card = run["result"]
            outputs.append({"run_id": run_id, "expected": row["human_verdict"], "actual": card["verdict"],
                            "behaviour_pass": behaviour(ops, run_id, run, card)})
        return outputs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labelled", type=Path, default=Path("eval/labelled"))
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--out", type=Path, default=Path("eval/results"))
    args = parser.parse_args()
    try:
        results = evaluate(read_labelled(args.labelled))
    except (ValueError, TimeoutError, httpx.HTTPError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")
    report = summarize(results)
    if args.baseline and args.baseline.exists():
        report["baseline"] = json.loads(args.baseline.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    (args.out / f"{stamp}.json").write_text(json.dumps({"results": results, **report}, indent=2), encoding="utf-8")
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
