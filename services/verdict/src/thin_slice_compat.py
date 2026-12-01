"""TEMPORARY thin-slice bridge. REMOVE when the real orchestrator (B-4) sends the full harness/04 request.

The bootstrap orchestrator stub posts `{"goal": ..., "scores": {dimension: number}}` to /verdict. The real M11 contract needs a profile,
evidence ids, gate inputs and per-dimension confidence, so that legacy body is expanded here with explicit, visible placeholder values
(model `stub@thin-slice`, evidence `card_0001#c1`). It exists only to keep `make thin-slice` green at every commit (CLAUDE.md section 3).
Nothing else in the service knows about it; real requests (scores as a LIST) never take this path.
"""

from __future__ import annotations

from typing import Any

from .config import DIMS

PLACEHOLDER_EVIDENCE = "card_0001#c1"


def is_thin_slice(body: dict[str, Any]) -> bool:
    return isinstance(body.get("scores"), dict) and "goal" in body and "profile" not in body


def expand(body: dict[str, Any]) -> dict[str, Any]:
    return {
        "idea_id": "idea_thin_slice",
        "version": 1,
        "run_id": "run_thin_slice",
        "profile": {
            "user_id": "thin-slice",
            "hours_per_week": 10,
            "weeks_available": 12,
            "team_size": 1,
            "compute": "laptop",
            "goal": body["goal"],
        },
        "scores": [
            {
                "dimension": d,
                "score": body["scores"][d],
                "confidence": 0.7,
                "evidence_ids": [PLACEHOLDER_EVIDENCE],
                "features": {},
                "reason": "thin-slice stub input",
                "rubric_version": f"{d}@v1",
                "model": "stub@thin-slice",
                "abstained": False,
            }
            for d in DIMS
        ],
        "gate_inputs": {"n_sources": 5, "n_platforms": 2, "estimated_effort_hours": 0, "risk_blockers": [], "duplicate_products": []},
        "objections": [],
    }
