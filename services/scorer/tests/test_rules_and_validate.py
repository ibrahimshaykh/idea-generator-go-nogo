"""M10: the deterministic rubric scorer and strict output validation."""

import json

import pytest
from m10 import rules
from m10.validate import parse_and_validate

IDS = ["card_8f21#c2", "card_77a1#c0", "card_91bc#c1"]


def run(dimension: str, features: dict, ids: list[str] | None = None) -> dict:
    return rules.score(dimension, features, IDS if ids is None else ids)


# ------------------------------------------------------------------ rules follow the v1 anchors


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ({"n_sources": 6, "n_platforms": 3, "complaint_count": 11, "trend_growth": 0.4}, 5),
        ({"n_sources": 4, "n_platforms": 2, "complaint_count": 5, "trend_growth": 0.0}, 4),
        ({"n_sources": 3, "n_platforms": 1, "complaint_count": 3}, 3),
        ({"n_sources": 2, "n_platforms": 1, "complaint_count": 1}, 2),
        ({"n_sources": 1, "n_platforms": 1}, 1),
    ],
)
def test_demand_pain_levels(features: dict, expected: int) -> None:
    assert run("demand_pain", features)["score"] == expected


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ({"n_direct_competitors": 1, "competitor_funding_median": 0, "saturation": 0.1}, 5),
        ({"n_direct_competitors": 2, "competitor_funding_median": 400_000, "saturation": 0.25}, 4),
        ({"n_direct_competitors": 4, "competitor_funding_median": 2_000_000, "saturation": 0.5}, 3),
        ({"n_direct_competitors": 6, "competitor_funding_median": 12_000_000, "saturation": 0.75}, 2),
        ({"n_direct_competitors": 11, "competitor_funding_median": 5_000_000, "saturation": 0.9}, 1),
        ({"n_direct_competitors": 14, "competitor_funding_median": 0, "saturation": 1.0}, 0),
    ],
)
def test_competition_levels_higher_is_less_crowded(features: dict, expected: int) -> None:
    assert run("competition", features)["score"] == expected


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ({"gap_coverage": 0.9, "feature_overlap_max": 0.2}, 5),
        ({"gap_coverage": 0.65, "feature_overlap_max": 0.45}, 4),
        ({"gap_coverage": 0.45, "feature_overlap_max": 0.55}, 3),
        ({"gap_coverage": 0.2, "feature_overlap_max": 0.7}, 2),
        ({"gap_coverage": 0.05, "feature_overlap_max": 0.9}, 1),
        ({"gap_coverage": 0.0, "feature_overlap_max": 1.0}, 0),
    ],
)
def test_differentiation_levels_and_the_duplicate_gate_pass_mark(features: dict, expected: int) -> None:
    assert run("differentiation", features)["score"] == expected


@pytest.mark.parametrize(("ratio", "expected"), [(3.0, 5), (1.5, 5), (1.25, 4), (1.0, 3), (0.87, 2), (0.8, 2), (0.5, 1), (0.025, 0)])
def test_feasibility_bands_match_the_rubric_exactly(ratio: float, expected: int) -> None:
    assert run("feasibility", {"hours_margin_ratio": ratio, "skill_match_ratio": 1.0, "compute_fit": 1})["score"] == expected


def test_feasibility_missing_skills_and_compute_cap_the_score() -> None:
    assert run("feasibility", {"hours_margin_ratio": 3.0, "skill_match_ratio": 0.2, "compute_fit": 1})["score"] == 2
    assert run("feasibility", {"hours_margin_ratio": 3.0, "skill_match_ratio": 1.0, "compute_fit": 0.5})["score"] == 3
    assert run("feasibility", {"hours_margin_ratio": 3.0, "compute_fit": 0})["score"] == 0


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ({"n_flags": 0}, 5),
        ({"n_flags": 1}, 4),
        ({"n_flags": 2}, 3),
        ({"n_flags": 3}, 2),
        ({"n_flags": 4, "safety_flag": 1, "privacy_flag": 1}, 1),
        ({"n_flags": 4, "n_blockers": 2}, 0),
    ],
)
def test_risk_levels_higher_is_safer(features: dict, expected: int) -> None:
    assert run("risk", features)["score"] == expected


@pytest.mark.parametrize(
    ("features", "expected"),
    [
        ({"interest_overlap_ratio": 1.0, "cv_value": 0.9}, 5),
        ({"interest_overlap_ratio": 0.7, "cv_value": 0.8}, 4),
        ({"interest_overlap_ratio": 0.5}, 3),
        ({"interest_overlap_ratio": 0.1, "skill_overlap_ratio": 0.9}, 2),
        ({"interest_overlap_ratio": 0.0, "skill_overlap_ratio": 0.1}, 1),
    ],
)
def test_learning_levels(features: dict, expected: int) -> None:
    assert run("learning", features)["score"] == expected


# ------------------------------------------------------------------ evidence rule: cite or abstain, never guess


@pytest.mark.parametrize("dimension", ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"])
def test_no_evidence_means_abstain(dimension: str) -> None:
    out = run(dimension, {"n_sources": 5, "n_platforms": 2, "hours_margin_ratio": 2, "n_flags": 0, "interest_overlap_ratio": 1}, ids=[])
    assert out["abstained"] is True and out["score"] is None and out["evidence_ids"] == [] and out["confidence"] == 0.0


@pytest.mark.parametrize("dimension", ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"])
def test_missing_features_mean_abstain_not_a_guess(dimension: str) -> None:
    out = run(dimension, {})
    assert out["abstained"] is True and out["score"] is None


def test_scored_output_cites_only_supplied_ids_and_has_bounded_confidence() -> None:
    out = run("demand_pain", {"n_sources": 6, "n_platforms": 3, "trend_growth": 0.4})
    assert out["abstained"] is False and set(out["evidence_ids"]) <= set(IDS) and 0 < out["confidence"] <= 0.9
    assert all(i in out["reason"] for i in out["evidence_ids"]) and out["model"] == "rules@v1"


# ------------------------------------------------------------------ validation


def good(**over) -> str:
    return json.dumps({"score": 3.5, "confidence": 0.7, "evidence_ids": ["card_8f21#c2"], "reason": "because", **over})


def test_valid_output_passes() -> None:
    answer, error = parse_and_validate(good(), set(IDS))
    assert error is None and answer["score"] == 3.5 and answer["abstained"] is False


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("not json", "invalid_json"),
        ("```json\n" + good() + "\n```", "invalid_json"),
        ("[1, 2]", "not_an_object"),
        (good(score=5.5), "bad_score"),
        (good(score=-1), "bad_score"),
        (good(score=None), "bad_score"),
        (good(confidence=1.2), "bad_confidence"),
        (good(evidence_ids=[]), "no_evidence_ids"),
        (good(evidence_ids=["card_dead#c9"]), "fabricated_evidence_ids:card_dead#c9"),
        (good(reason=""), "bad_reason"),
        (good(verdict="GO"), "unexpected_keys:verdict"),
        (good(abstained="no"), "abstained_not_bool"),
    ],
)
def test_invalid_outputs_are_rejected_with_a_reason(text: str, code: str) -> None:
    answer, error = parse_and_validate(text, set(IDS))
    assert answer is None and error == code


def test_abstention_must_carry_no_score_and_no_ids() -> None:
    ok, error = parse_and_validate(
        json.dumps({"score": None, "confidence": 0.0, "evidence_ids": [], "reason": "none", "abstained": True}), set(IDS)
    )
    assert error is None and ok["abstained"] is True
    bad, code = parse_and_validate(
        json.dumps({"score": 3, "confidence": 0.0, "evidence_ids": [], "reason": "x", "abstained": True}), set(IDS)
    )
    assert bad is None and code == "abstained_with_content"


def test_learning_without_interests_is_judged_from_skills() -> None:
    repeats = run("learning", {"interest_overlap_ratio": None, "skill_overlap_ratio": 1.0, "cv_value": 0.6})
    new_skill = run("learning", {"interest_overlap_ratio": None, "skill_overlap_ratio": 0.3, "cv_value": 0.7})
    assert (repeats["score"], new_skill["score"]) == (2.0, 3.0)
    assert run("learning", {"interest_overlap_ratio": None, "skill_overlap_ratio": None, "cv_value": 0.6})["abstained"]
