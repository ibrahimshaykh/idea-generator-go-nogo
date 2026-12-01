"""Output validation for model scores (harness/14 runtime behaviour): strict JSON, schema, real evidence ids, no verdict-shaped keys."""

from __future__ import annotations

import json
from typing import Any

ALLOWED_KEYS = {"score", "confidence", "evidence_ids", "reason", "abstained"}
MAX_REASON = 600


def parse_and_validate(text: str, supplied_ids: set[str]) -> tuple[dict[str, Any] | None, str | None]:
    """(answer, None) when valid, else (None, error_code). Strict: no code fences, no prose around the JSON."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None, "invalid_json"
    if not isinstance(data, dict):
        return None, "not_an_object"
    extra = set(data) - ALLOWED_KEYS
    if extra:
        return None, f"unexpected_keys:{','.join(sorted(extra))}"  # a model that adds `verdict` (or anything else) is rejected
    abstained = data.get("abstained", False)
    if not isinstance(abstained, bool):
        return None, "abstained_not_bool"
    reason = data.get("reason")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > MAX_REASON:
        return None, "bad_reason"
    confidence = data.get("confidence")
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        return None, "bad_confidence"
    ids = data.get("evidence_ids")
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return None, "bad_evidence_ids"
    if abstained:
        if data.get("score") is not None or ids:
            return None, "abstained_with_content"
        return {**data, "abstained": True}, None
    score = data.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 5:
        return None, "bad_score"
    if not ids:
        return None, "no_evidence_ids"
    fabricated = [i for i in ids if i not in supplied_ids]
    if fabricated:
        return None, f"fabricated_evidence_ids:{','.join(fabricated)}"
    return {**data, "abstained": False}, None
