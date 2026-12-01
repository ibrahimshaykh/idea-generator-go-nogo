"""Threshold edges, the floor, PIVOT's two causes, the confidence formula and the second INSUFFICIENT path."""

import dataclasses
from decimal import Decimal as D

import pytest

DIMS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")


def _all(value: str, **override: str) -> dict[str, D]:
    return {d: D(override.get(d, value)) for d in DIMS}


@pytest.mark.parametrize(
    ("score", "verdict"),
    [("70.0", "GO"), ("69.99", "PIVOT"), ("50.0", "PIVOT"), ("49.99", "NO-GO"), ("100", "GO"), ("0", "NO-GO")],
)
def test_threshold_edges(engine, cfg, score, verdict) -> None:
    assert engine.decide(D(score), _all("3"), cfg)[0] == verdict


@pytest.mark.parametrize(("value", "breach"), [("1.5", False), ("1.49", True)])
def test_floor_edge_applies_to_the_first_five(engine, cfg, value, breach) -> None:
    verdict, breaching = engine.decide(D("80"), _all("3", feasibility=value), cfg)
    assert bool(breaching) is breach
    assert verdict == ("PIVOT" if breach else "GO")


def test_learning_zero_does_not_breach_the_floor(engine, cfg) -> None:
    verdict, breaching = engine.decide(D("80"), _all("3", learning="0"), cfg)
    assert verdict == "GO" and breaching == []


def test_high_score_with_floor_breach_is_pivot_and_names_the_weakest(engine, cfg, req) -> None:
    card = engine.evaluate(
        req(scores={"demand_pain": 5, "competition": 1.0, "differentiation": 5, "feasibility": 5, "risk": 5, "learning": 5}), cfg
    )
    assert card["score"] == 88.0 and card["verdict"] == "PIVOT"
    assert card["weakest_dimension"] == "competition"


def test_weakest_prefers_breaching_dimension_and_breaks_ties_in_canonical_order(engine) -> None:
    scores = _all("3", demand_pain="1.0", feasibility="1.0", learning="0.5")
    assert engine.weakest(scores, ["demand_pain", "feasibility"]) == "demand_pain"  # tie -> canonical order
    assert engine.weakest(scores, []) == "learning"  # no breach -> lowest of all six


def test_pivot_between_thresholds_names_weakest(engine, cfg, req) -> None:
    card = engine.evaluate(
        req(scores={"demand_pain": 2.0, "competition": 2.0, "differentiation": 3.0, "feasibility": 3.0, "risk": 3.0, "learning": 3.0}), cfg
    )
    assert card["verdict"] == "PIVOT" and card["weakest_dimension"] in ("demand_pain", "competition")


def test_no_go_below_t_no(engine, cfg, req) -> None:
    card = engine.evaluate(req(scores={d: 1.4 for d in DIMS}), cfg)
    assert card["verdict"] == "NO-GO" and card["score"] == 28.0


def test_verdict_is_never_borderline(engine, cfg, req) -> None:
    for scores in ({}, {"competition": 3.0}, {"competition": 1.0}, {d: 0.5 for d in DIMS}):
        assert engine.evaluate(req(scores=scores), cfg)["verdict"] in ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")


# ------------------------------------------------------------------ confidence


def test_confidence_formula_to_four_decimals(engine, cfg) -> None:
    assert engine.confidence([D("0.7")] * 6, 5, cfg) == D("0.79")  # 0.7*0.7 + 0.3*1
    assert engine.confidence([D("0.6")] * 6, 2, cfg) == D("0.54")  # 0.42 + 0.12
    assert engine.confidence([D("0.6")] * 6, 50, cfg) == D("0.72")  # coverage is capped at 1


def test_confidence_below_half_is_insufficient_even_when_score_and_gates_pass(engine, cfg, req) -> None:
    card = engine.evaluate(req(conf=0.4, n_sources=3), cfg)  # 0.28 + 0.18 = 0.46
    assert card["verdict"] == "INSUFFICIENT_EVIDENCE" and card["confidence"] == 0.46
    assert card["score"] == 70.5  # score is kept: S3 ran before the confidence path
    assert card["gates"] == {"evidence": "pass", "feasibility": "pass", "risk": "pass", "duplicate": "pass"}
    assert card["sensitivity"]["runs"] == 0 and card["stability"] == "STABLE"
    assert "confidence" in card["gate_detail"]


def test_confidence_exactly_at_the_minimum_passes_and_just_below_fails(engine, cfg, req) -> None:
    at = dataclasses.replace(cfg, confidence_min=D("0.79"))
    below = dataclasses.replace(cfg, confidence_min=D("0.7901"))
    assert engine.evaluate(req(), at)["verdict"] == "GO"  # strictly "<": equal passes
    assert engine.evaluate(req(), below)["verdict"] == "INSUFFICIENT_EVIDENCE"


def test_insufficient_comes_before_the_t_go_comparison(engine, cfg, req) -> None:
    card = engine.evaluate(req(scores={d: 5 for d in DIMS}, conf=0.3, n_sources=3), cfg)
    assert card["score"] == 100.0 and card["verdict"] == "INSUFFICIENT_EVIDENCE"
