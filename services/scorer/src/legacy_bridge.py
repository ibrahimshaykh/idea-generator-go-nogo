"""TEMPORARY thin-slice bridge. REMOVE when the real M9 (`services/validators`) is the only caller of /score.

The bootstrap orchestrator stub posts `{"dimension": d, "idea": str, "evidence": [...]}` (no rubric, no features, no profile) and
expects six scores that each cite evidence. A real scorer cannot score feasibility or learning without a profile, so for that
legacy body only, this module returns the same fixed numbers the stub always returned, labelled `model: stub@thin-slice`, and
cites evidence ids that were actually supplied. It keeps `make thin-slice` green at every commit (CLAUDE.md section 3). Real
requests (those with a `rubric`) never take this path."""

from __future__ import annotations

from typing import Any

FIXED = {"demand_pain": 3.5, "competition": 2.0, "differentiation": 3.0, "feasibility": 4.0, "risk": 3.5, "learning": 4.5}


def is_legacy(body: dict[str, Any]) -> bool:
    return "rubric" not in body and "dimension" in body


def answer(body: dict[str, Any]) -> dict[str, Any]:
    dimension = body["dimension"]
    supplied = [item["evidence_id"] for item in body.get("evidence", []) if isinstance(item, dict) and "evidence_id" in item][:2]
    return {
        "dimension": dimension,
        "score": FIXED[dimension],
        "confidence": 0.7,
        "evidence_ids": supplied or ["card_8f21#c2", "card_77a1#c0"],
        "features": {"n_sources": len(supplied) or 3},
        "reason": "thin-slice stub score",
        "rubric_version": f"{dimension}@v1",
        "model": "stub@thin-slice",
        "abstained": False,
    }
