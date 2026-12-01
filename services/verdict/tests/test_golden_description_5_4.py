"""MANDATORY golden tests (Description 5.4, harness/15 section 4), tolerance 0.05."""

from decimal import Decimal as D

TOL = 0.05
DIMS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")


def _scores(card: dict) -> dict[str, D]:
    return {s["dimension"]: D(str(s["score"])) for s in card["scores"]}


def test_a_base_case_is_70_5_go(engine, cfg, req) -> None:
    card = engine.evaluate(req(), cfg)
    assert abs(card["score"] - 70.5) < TOL
    assert card["verdict"] == "GO"  # >= T_go 70 and no floor breach
    assert card["weights"] == {
        "demand_pain": 15.0,
        "competition": 15.0,
        "differentiation": 15.0,
        "feasibility": 25.0,
        "risk": 10.0,
        "learning": 20.0,
    }


def test_b_feasibility_weight_25_to_20_gives_69_87_pivot_run_and_borderline_go(engine, cfg, req) -> None:
    weights = cfg.presets["portfolio"]
    perturbed = engine.perturbed_weights(weights, DIMS.index("feasibility"), -1, cfg.weight_delta)
    assert perturbed[3] == D(20)
    # the 5 freed points are shared IN PROPORTION (factor 80/75), not equally
    assert [round(float(w), 3) for i, w in enumerate(perturbed) if i != 3] == [16.0, 16.0, 16.0, 10.667, 21.333]
    assert abs(sum(perturbed) - 100) < D("1e-9")
    scores = _scores(engine.evaluate(req(), cfg))
    assert abs(float(engine.weighted_score(perturbed, scores)) - 69.87) < TOL
    assert engine.decide(engine.weighted_score(perturbed, scores), scores, cfg)[0] == "PIVOT"

    card = engine.evaluate(req(), cfg)
    assert card["verdict"] == "GO" and card["stability"] == "BORDERLINE"  # BORDERLINE is a stability, never a verdict
    flip = next(f for f in card["sensitivity"]["flips"] if f["dimension"] == "feasibility" and f["change"] == "-20%")
    assert flip["verdict"] == "PIVOT" and abs(flip["score"] - 69.87) < TOL


def test_c_competition_3_is_73_5_and_stable_go(engine, cfg, req) -> None:
    card = engine.evaluate(req(scores={"competition": 3.0}), cfg)
    assert abs(card["score"] - 73.5) < TOL and card["verdict"] == "GO"
    assert card["sensitivity"]["runs"] == 14 and card["sensitivity"]["flipped"] == 0
    assert card["stability"] == "STABLE"
    scores = _scores(card)
    perturbed = engine.perturbed_weights(cfg.presets["portfolio"], DIMS.index("feasibility"), -1, cfg.weight_delta)
    assert abs(float(engine.weighted_score(perturbed, scores)) - 73.07) < TOL


def test_reference_run_of_the_base_card(engine, cfg, req) -> None:
    card = engine.evaluate(req(), cfg)
    sens = card["sensitivity"]
    assert sens["runs"] == 14 and sens["flipped"] == 4 and card["stability"] == "BORDERLINE"
    assert card["weakest_dimension"] == "competition"
    got = {(f["dimension"], f["change"]): f["score"] for f in sens["flips"]}
    assert abs(got[("competition", "+20%")] - 69.42) < TOL
    assert abs(got[("feasibility", "-20%")] - 69.87) < TOL
    assert abs(got[("learning", "-20%")] - 69.53) < TOL
    assert abs(got[("demand_pain", "-1")] - 67.50) < TOL
    assert card["confidence"] == 0.79  # 0.7 * 0.7 + 0.3 * min(1, 5/5)
