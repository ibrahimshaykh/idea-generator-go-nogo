"""Exercise the real authenticated gateway and wait for a persisted verdict card."""

import json
import os
import secrets
import time
from urllib.request import Request, urlopen
from uuid import uuid4


def main() -> None:
    gateway = os.environ["GATEWAY_URL"].rstrip("/")
    headers = {"Content-Type": "application/json"}

    def call(path: str, body: dict | None = None, method: str = "GET") -> dict:
        request = Request(gateway + path, data=json.dumps(body).encode() if body is not None else None, headers=headers, method=method)
        with urlopen(request, timeout=12) as response:
            return json.load(response)

    call("/ready")
    user = call("/auth/register", {"email": f"smoke-{uuid4().hex}@example.org", "password": secrets.token_urlsafe(24)}, "POST")
    headers["Authorization"] = f"Bearer {user['token']}"
    call("/profile", {
        "skills": ["python", "web"], "hours_per_week": 12, "weeks_available": 12,
        "team_size": 2, "compute": "laptop", "goal": "portfolio",
    }, "PUT")
    started = call("/validate", {
        "title": "Offline-first habit tracker",
        "idea_text": "An offline-first habit tracker for students. It records daily routines, reminders, streaks and weekly charts.",
    }, "POST")
    run_id = started["run_id"]
    for _ in range(120):
        run = call(f"/runs/{run_id}")
        if run["status"] == "awaiting_answer":
            call(f"/runs/{run_id}/answer", {
                "question_id": run["pending_question"]["question_id"], "answer": "University students tracking study routines",
            }, "POST")
        if run["status"] == "awaiting_approval":
            call(f"/runs/{run_id}/approve", {"approval_id": run["pending_approval"]["approval_id"], "decision": "declined"}, "POST")
        if run["status"] == "done":
            card = run["result"]
            assert card["run_id"] == run_id and card["idea_id"] == started["idea_id"]
            assert len(card["scores"]) == 6
            evidence = {item["evidence_id"] for item in card["evidence"]}
            assert evidence, "The smoke test requires an ingested knowledge base"
            assert any(not score["abstained"] for score in card["scores"]), "Every dimension abstained"
            assert all(score["abstained"] or set(score["evidence_ids"]) <= evidence for score in card["scores"])
            versions = call(f"/ideas/{started['idea_id']}/versions")["versions"]
            assert versions[0]["verdict"] == card["verdict"]
            print(f"SMOKE OK {card['verdict']} {card['score']} ({card['run_id']})")
            return
        if run["status"] in {"failed", "stopped_budget"}:
            raise RuntimeError(f"Validation ended with {run['status']}")
        time.sleep(1)
    raise TimeoutError("No verdict within 120 polls")


if __name__ == "__main__":
    main()
