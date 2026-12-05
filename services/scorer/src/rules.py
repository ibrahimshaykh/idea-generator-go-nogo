"""Deterministic rubric scorer: implements the v1 anchors of `rubrics/*.yaml` from the computed features. It is the `rules@v1`
backend.

Why it exists: (1) a transparent BASELINE for the base/fine-tuned/hosted comparison (harness/14), (2) a development and CI backend
that needs no model and no API key, (3) the sanity reference that M9 post-validation compares model scores against. It never sees
a verdict: it scores one dimension. Missing inputs never produce a guess: a dimension whose required features are absent abstains."""

from __future__ import annotations

from typing import Any

MODEL = "rules@v1"


def _n(features: dict[str, Any], key: str) -> float | None:
    value = features.get(key)
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _demand(f: dict[str, Any]) -> tuple[int, str] | None:
    n, p, c, g = _n(f, "n_sources"), _n(f, "n_platforms"), _n(f, "complaint_count") or 0, _n(f, "trend_growth")
    if not n:
        return None
    p = p or 1
    if n >= 5 and p >= 2 and g is not None and g > 0:
        return 5, f"{int(n)} independent sources on {int(p)} platforms and a rising trend ({g:+.2f})"
    if n >= 4 and p >= 2 and (c >= 4 or n >= 5):
        return 4, f"{int(n)} sources on {int(p)} platforms and {int(c)} recurring complaints; no growth signal"
    if n >= 3 or (n >= 2 and p >= 2):
        return 3, f"{int(n)} sources on {int(p)} platform(s); not clearly recurring or growing"
    if n >= 2:
        return 2, f"{int(n)} sources on a single platform"
    return 1, "a single mention of the problem"


def _competition(f: dict[str, Any]) -> tuple[int, str] | None:
    n, funding, saturation = _n(f, "n_direct_competitors"), _n(f, "competitor_funding_median") or 0, _n(f, "saturation") or 0
    if n is None:
        return None
    if saturation >= 0.95 or n >= 12:
        return 0, f"saturated market: {int(n)} direct competitors, saturation {saturation:.2f}"
    if n >= 8 or saturation >= 0.85:
        return 1, f"{int(n)} direct competitors and a crowded field (saturation {saturation:.2f})"
    if n >= 5 or funding > 10_000_000:
        return 2, f"{int(n)} direct competitors, median funding {funding:,.0f} USD"
    if n >= 3:
        return 3, f"{int(n)} direct competitors"
    if n >= 2 or funding >= 1_000_000:
        return 4, f"{int(n)} direct competitors, median funding {funding:,.0f} USD"
    return 5, f"{int(n)} direct competitors and low saturation: room to enter"


def _differentiation(f: dict[str, Any]) -> tuple[int, str] | None:
    gap, overlap = _n(f, "gap_coverage"), _n(f, "feature_overlap_max")
    if gap is None or overlap is None:
        return None
    if overlap >= 0.95 and gap <= 0.05:
        return 0, f"duplicate: feature overlap {overlap:.2f} with the closest competitor and no uncovered gap"
    if overlap > 0.8:
        return 1, f"only cosmetic differences: overlap {overlap:.2f}"
    if gap >= 0.8 and overlap <= 0.3:
        return 5, f"clear uncovered gap ({gap:.2f}) and low overlap ({overlap:.2f})"
    if gap >= 0.6 and overlap <= 0.5:
        return 4, f"stated gap ({gap:.2f}) most competitors miss; overlap {overlap:.2f}"
    if gap >= 0.4:
        return 3, f"a gap the closest competitor does not address ({gap:.2f}); the duplicate-gate pass mark"
    return 2, f"vague gap ({gap:.2f}) and overlap {overlap:.2f}"


def _feasibility(f: dict[str, Any]) -> tuple[int, str] | None:
    ratio = _n(f, "hours_margin_ratio")
    if ratio is None:
        return None
    skills, compute = _n(f, "skill_match_ratio"), _n(f, "compute_fit")
    level = next((lv for floor, lv in ((1.5, 5), (1.25, 4), (1.0, 3), (0.8, 2), (0.5, 1)) if ratio >= floor), 0)
    note = f"hours margin ratio {ratio:.2f}"
    if compute is not None and compute <= 0:
        return 0, f"{note}, but the required compute is out of reach"
    if skills is not None and skills < 0.4:
        level = min(level, 2)
        note += f", only {skills:.0%} of the needed skills"
    if compute is not None and compute < 1:
        level = min(level, 3)
        note += ", compute is borderline"
    return level, note


def _risk(f: dict[str, Any]) -> tuple[int, str] | None:
    flags, blockers = _n(f, "n_flags"), _n(f, "n_blockers") or 0
    if flags is None:
        return None
    if blockers >= 1:
        return 0, f"{int(blockers)} hard blocker(s)"
    if f.get("safety_flag") and (f.get("privacy_flag") or f.get("legal_flag")):
        return 1, "safety combined with privacy/legal flags: not realistically mitigable in a student project"
    for limit, level in ((0, 5), (1, 4), (2, 3), (3, 2)):
        if flags <= limit:
            return level, f"{int(flags)} risk flag(s)"
    return 1, f"{int(flags)} risk flags"


def _learning(f: dict[str, Any]) -> tuple[int, str] | None:
    interest, skill, cv = _n(f, "interest_overlap_ratio"), _n(f, "skill_overlap_ratio"), _n(f, "cv_value")
    if interest is None and skill is None:  # rubric: abstain only when neither can be cited
        return None
    cv = cv if cv is not None else 0.5
    if interest is None:
        if skill is not None and skill >= 0.8 and cv < 0.8:
            return 2, "mostly repeats skills the student already has (no interests stated)"
        return 3, "a solid general skill with moderate or better CV value (no interests stated)"
    if interest >= 0.8 and cv >= 0.8:
        return 5, f"covers {interest:.0%} of the wanted skills and is strong CV material"
    if interest >= 0.6:
        return 4, f"covers {interest:.0%} of the wanted skills"
    if interest >= 0.4:
        return 3, f"covers {interest:.0%} of the wanted skills"
    if skill is not None and skill >= 0.8:
        return 2, "mostly repeats skills the student already has"
    return 1, "little the student wants to learn"


RULES = {
    "demand_pain": _demand,
    "competition": _competition,
    "differentiation": _differentiation,
    "feasibility": _feasibility,
    "risk": _risk,
    "learning": _learning,
}


def score(dimension: str, features: dict[str, Any], evidence_ids: list[str]) -> dict[str, Any]:
    """One DimensionScore-shaped dict. Abstains when the features the rubric needs are missing or no evidence id can be cited."""
    result = RULES[dimension](features)
    if result is None or not evidence_ids:
        reason = "no evidence retrieved for this dimension" if not evidence_ids else f"the features {dimension} needs are missing"
        return {"score": None, "confidence": 0.0, "evidence_ids": [], "reason": f"abstained: {reason}", "abstained": True, "model": MODEL}
    level, why = result
    cited = evidence_ids[:3]
    confidence = min(0.9, 0.45 + 0.07 * min(len(evidence_ids), 6))
    return {
        "score": float(level),
        "confidence": round(confidence, 4),
        "evidence_ids": cited,
        "reason": f"{why} (evidence: {', '.join(cited)})",
        "abstained": False,
        "model": MODEL,
    }
