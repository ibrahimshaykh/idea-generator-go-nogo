"""End-to-end check on the cluster (phase P2): one real idea -> M9 -> six scores with KB evidence ids -> M11 verdict card.

Run it with port-forwards to the two services (set VALIDATORS_URL and VERDICT_URL to the forwarded addresses):
    python services/validators/integration/e2e_validate.py

It prints the verdict card and exits non-zero if any acceptance condition fails. The orchestrator (Stream B, B-4) performs these
same two calls."""

from __future__ import annotations

import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

VALIDATORS = os.environ["VALIDATORS_URL"].rstrip("/")
VERDICT = os.environ["VERDICT_URL"].rstrip("/")

IDEA = {
    "title": "Offline-first habit tracker",
    "text": "A habit tracker that works offline and keeps all data on the device, for students who want privacy.",
    "core_features": [
        "habit list with daily check-ins",
        "streak statistics dashboard",
        "local-only storage with export",
        "reminder notifications",
    ],
    "customer": "students",
    "niche": "productivity",
    "named_competitors": ["Habitica"],
}
PROFILE = {
    "user_id": "e2e-student",
    "skills": ["python", "react", "sql"],
    "hours_per_week": 10,
    "weeks_available": 12,
    "team_size": 1,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": ["privacy", "habit tracking", "offline"],
}


def post(url: str, body: dict[str, Any]) -> dict[str, Any]:
    """POST JSON, retrying a few times when a kubectl port-forward has just restarted and drops the first connection."""
    for attempt in range(4):
        request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (service URL supplied by the operator)
                return json.loads(response.read())  # type: ignore[no-any-return]
        except (ConnectionError, http.client.RemoteDisconnected, urllib.error.URLError):
            if attempt == 3:
                raise
            time.sleep(3)
    raise RuntimeError("unreachable")


def main() -> int:
    validated = post(f"{VALIDATORS}/validate-idea", {"idea": IDEA, "profile": PROFILE, "run_id": "e2e-1"})
    print("scores:")
    for s in validated["scores"]:
        head = f"  {s['dimension']:16s} score={s['score']} conf={s['confidence']} model={s['model']}"
        print(head, f"evidence={s['evidence_ids'][:2]} abstained={s['abstained']}")
    print("gate_inputs:", json.dumps(validated["gate_inputs"]))

    request = {
        "idea_id": "idea_e2e",
        "version": 1,
        "run_id": "e2e-1",
        "profile": PROFILE,
        "scores": validated["scores"],
        "gate_inputs": validated["gate_inputs"],
        "objections": [],
    }
    card = post(f"{VERDICT}/verdict", request)
    print(f"\nVERDICT {card['verdict']} stability={card['stability']} score={card['score']} confidence={card['confidence']}")
    print("gates:", card["gates"], "| gate_detail:", card["gate_detail"])
    print(
        "weakest:",
        card["weakest_dimension"],
        "| sensitivity:",
        card["sensitivity"]["runs"],
        "runs,",
        card["sensitivity"]["flipped"],
        "flipped",
    )
    for change in card["what_would_make_go"]:
        print("  what would make it GO:", change)

    failures = []
    if len(validated["scores"]) != 6:
        failures.append("expected six scores")
    if all(s["abstained"] for s in validated["scores"]):
        failures.append("every dimension abstained: a dependency is failing or too slow")
    if any(not s["abstained"] and not s["evidence_ids"] for s in validated["scores"]):
        failures.append("a non-abstained score has no evidence ids")
    if any(not i.startswith("card_") or "#c" not in i for s in validated["scores"] for i in s["evidence_ids"]):
        failures.append("an evidence id lost its card id")
    if card["verdict"] not in ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE") or card["sensitivity"]["runs"] not in (0, 14):
        failures.append("verdict card is malformed")
    print("\nE2E", "FAIL: " + "; ".join(failures) if failures else "OK")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
