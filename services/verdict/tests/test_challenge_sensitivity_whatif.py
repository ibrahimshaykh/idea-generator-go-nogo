"""Challenge penalty, sensitivity (exactly 14 runs, proportional redistribution) and the what-if search."""

from decimal import Decimal as D

import pytest

DIMS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")


def _score(card: dict, dim: str) -> dict:
    return next(s for s in card["scores"] if s["dimension"] == dim)


# ------------------------------------------------------------------ challenge


@pytest.mark.parametrize(
    ("accepted", "score", "conf"),
    [(0, 2.0, 0.7), (1, 1.5, 0.6), (2, 1.0, 0.5), (3, 1.0, 0.4)],  # -0.5 each, capped at -1.0; -0.1 confidence EACH (not capped)
)
def test_challenge_penalty(engine, cfg, req, accepted, score, conf) -> None:
    card = engine.evaluate(req(objections=tuple(("competition", True) for _ in range(accepted))), cfg)
    got = _score(card, "competition")
    assert got["score"] == score and got["confidence"] == conf


def test_unsupported_objections_are_ignored(engine, cfg, req) -> None:
    card = engine.evaluate(req(objections=(("competition", False), ("risk", False))), cfg)
    assert _score(card, "competition")["score"] == 2.0 and _score(card, "competition")["confidence"] == 0.7


def test_challenge_clamps_at_zero_score_and_zero_confidence(engine, cfg, req) -> None:
    card = engine.evaluate(req(scores={"competition": 0.5}, confs={"competition": 0.05}, objections=(("competition", True),)), cfg)
    assert _score(card, "competition")["score"] == 0.0 and _score(card, "competition")["confidence"] == 0.0


def test_challenge_only_touches_the_named_dimension(engine, cfg, req) -> None:
    card = engine.evaluate(req(objections=(("risk", True),)), cfg)
    assert _score(card, "risk")["score"] == 3.0 and _score(card, "demand_pain")["score"] == 3.5


# ------------------------------------------------------------------ sensitivity


def test_exactly_14_runs_on_every_scored_path(engine, cfg, req) -> None:
    for scores in ({}, {"competition": 3.0}, {d: 1.0 for d in DIMS}, {d: 5.0 for d in DIMS}):
        assert engine.evaluate(req(scores=scores), cfg)["sensitivity"]["runs"] == 14


def test_second_profile_redistributes_in_proportion_not_in_equal_shares(engine, cfg) -> None:
    startup = cfg.presets["startup"]
    assert [float(w) for w in startup] == [25, 20, 20, 15, 15, 5]
    got = engine.perturbed_weights(startup, 0, -1, cfg.weight_delta)
    assert [round(float(w), 4) for w in got] == [20.0, 21.3333, 21.3333, 16.0, 16.0, 5.3333]
    assert [round(float(w)) for w in got] != [20, 21, 21, 16, 16, 6]  # the equal-share vector is wrong
    assert abs(sum(got) - 100) < D("1e-9")


@pytest.mark.parametrize("goal", ["startup", "portfolio", "course_project"])
def test_weights_always_resum_to_100_and_plus_20_percent_works(engine, cfg, goal) -> None:
    weights = cfg.presets[goal]
    for i in range(6):
        for sign in (1, -1):
            got = engine.perturbed_weights(weights, i, sign, cfg.weight_delta)
            assert abs(sum(got) - 100) < D("1e-9")
            assert got[i] == weights[i] * (1 + sign * D("0.2"))


def test_score_perturbation_clamps_at_5_and_0(engine, cfg, req) -> None:
    for value in (5.0, 0.0):
        card = engine.evaluate(req(scores={d: value for d in DIMS}), cfg)
        assert card["sensitivity"]["runs"] == 14  # clamped runs are still counted


def test_least_confident_tie_goes_to_canonical_order_and_lowest_confidence_wins(engine, cfg, req) -> None:
    tie = engine.evaluate(req(), cfg)
    assert any(f["kind"] == "score" and f["dimension"] == "demand_pain" for f in tie["sensitivity"]["flips"])  # all 0.7 -> first
    card = engine.evaluate(req(confs={"competition": 0.6}), cfg)
    kinds = [f for f in card["sensitivity"]["flips"] if f["kind"] == "score"]
    assert all(f["dimension"] == "competition" for f in kinds)  # 0.6 is the least confident


def test_flips_reduce_to_stability(engine, cfg, req) -> None:
    card = engine.evaluate(req(), cfg)
    assert card["sensitivity"]["flipped"] == len(card["sensitivity"]["flips"]) == 4
    assert card["stability"] == "BORDERLINE"


def test_differentiation_perturbation_is_re_gated_by_g4(engine, cfg, req) -> None:
    """Least-confident = differentiation at exactly 3.0 with a duplicate: -1 drops it under the waiver, so that run is NO-GO."""
    card = engine.evaluate(req(dups=("Rival",), confs={"differentiation": 0.5}), cfg)
    flip = next(f for f in card["sensitivity"]["flips"] if f["kind"] == "score")
    assert flip["dimension"] == "differentiation" and flip["change"] == "-1" and flip["verdict"] == "NO-GO"


# ------------------------------------------------------------------ what-if


def test_what_if_example_raise_competition_2_to_3(engine, cfg, req) -> None:
    card = engine.evaluate(req(), cfg)  # GO but BORDERLINE -> candidates are offered
    first = card["what_would_make_go"][0]
    assert first == {"change": "Raise competition from 2.0 to 3.0", "new_score": 73.5, "new_verdict": "GO"}
    assert 1 <= len(card["what_would_make_go"]) <= 3


def test_what_if_is_empty_for_a_stable_go(engine, cfg, req) -> None:
    card = engine.evaluate(req(scores={"competition": 3.0}), cfg)
    assert card["what_would_make_go"] == [] and "what_would_make_go" not in card["gate_detail"]


def test_what_if_each_candidate_is_a_real_stable_go(engine, cfg, req) -> None:
    card = engine.evaluate(
        req(scores={"demand_pain": 3.0, "competition": 2.0, "differentiation": 3.0, "feasibility": 3.5, "risk": 3.0, "learning": 4.0}), cfg
    )
    assert card["verdict"] in ("PIVOT", "GO")
    for candidate in card["what_would_make_go"]:
        dim = candidate["change"].split()[1]
        target = float(candidate["change"].split()[-1])
        rerun = engine.evaluate(req(scores={**{s["dimension"]: s["score"] for s in card["scores"]}, dim: target}), cfg)
        assert rerun["verdict"] == "GO" and rerun["stability"] == "STABLE" and rerun["score"] == candidate["new_score"]


def test_what_if_none_exists_is_reported(engine, cfg, req) -> None:
    card = engine.evaluate(req(scores={d: 1.4 for d in DIMS}), cfg)
    assert card["verdict"] == "NO-GO" and card["what_would_make_go"] == []
    assert card["gate_detail"]["what_would_make_go"] == "no single-dimension change reaches a stable GO"


def test_whatif_endpoint_applies_a_change_without_mutating_anything(client, req) -> None:
    body = {**req(), "apply": {"dimension": "competition", "new_score": 3.0}}
    first = client.post("/whatif", json=body)
    assert first.status_code == 200
    card = first.json()
    assert card["score"] == 73.5 and card["verdict"] == "GO" and card["stability"] == "STABLE"
    assert client.post("/verdict", json=req()).json()["score"] == 70.5  # the original request is unaffected


def test_whatif_requires_apply_and_rejects_abstained_dimension(client, req) -> None:
    assert client.post("/whatif", json=req()).json()["error"]["code"] == "VALIDATION_ERROR"
    body = {**req(abstain=("risk",)), "apply": {"dimension": "risk", "new_score": 3.0}}
    assert client.post("/whatif", json=body).json()["error"]["code"] in ("WHATIF_INVALID", "EVIDENCE_REQUIRED")
