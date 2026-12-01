"""Gates G1-G4: pass, fail, boundary and ORDER (harness/15 section 5)."""

import pytest

PASS = {"evidence": "pass", "feasibility": "pass", "risk": "pass", "duplicate": "pass"}


def test_all_gates_pass_on_the_base_case(engine, cfg, req) -> None:
    assert engine.evaluate(req(), cfg)["gates"] == PASS


def test_g1_boundary_3_sources_2_platforms_passes(engine, cfg, req) -> None:
    assert engine.evaluate(req(n_sources=3, n_platforms=2), cfg)["gates"]["evidence"] == "pass"


def test_g1_fail_reports_the_numbers_verbatim_and_never_guesses(engine, cfg, req) -> None:
    card = engine.evaluate(req(n_sources=2, n_platforms=1), cfg)
    assert card["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert card["gate_detail"]["evidence"] == "need >=3 independent sources on >=2 platforms; found 2 sources on 1 platform"
    assert card["gates"] == {"evidence": "fail", "feasibility": "skipped", "risk": "skipped", "duplicate": "skipped"}
    assert card["score"] is None and card["confidence"] is None and card["stability"] == "STABLE"
    assert card["sensitivity"] == {"runs": 0, "flipped": 0, "flips": []}
    assert card["weakest_dimension"] is None and card["what_would_make_go"] == []


def test_g1_singular_wording(engine, cfg, req) -> None:
    assert "found 1 source on 1 platform" in engine.evaluate(req(n_sources=1, n_platforms=1), cfg)["gate_detail"]["evidence"]


def test_g1_fails_when_a_dimension_abstained(engine, cfg, req) -> None:
    card = engine.evaluate(req(abstain=("risk",)), cfg)
    assert card["verdict"] == "INSUFFICIENT_EVIDENCE"
    assert card["gate_detail"]["evidence"].endswith("abstained: risk")
    risk = next(s for s in card["scores"] if s["dimension"] == "risk")
    assert risk["abstained"] is True and risk["score"] is None


def test_g2_boundary_effort_equal_to_available_passes(engine, cfg, req) -> None:
    assert engine.evaluate(req(effort=120, hours_per_week=10, weeks=12, team=1), cfg)["gates"]["feasibility"] == "pass"


def test_g2_fail_shows_the_hours_gap(engine, cfg, req) -> None:
    card = engine.evaluate(req(effort=240, hours_per_week=10, weeks=12, team=1), cfg)
    assert card["verdict"] == "NO-GO"
    assert card["gate_detail"]["feasibility"] == "needs 240.0 h, student has 120.0 h (hours gap 120.0 h)"
    assert card["gates"] == {"evidence": "pass", "feasibility": "fail", "risk": "skipped", "duplicate": "skipped"}
    assert card["score"] is None


def test_g2_budget_multiplies_hours_weeks_and_team(engine, cfg, req) -> None:
    assert engine.evaluate(req(effort=240, hours_per_week=10, weeks=12, team=2), cfg)["gates"]["feasibility"] == "pass"


def test_g3_blockers_fail_and_are_semicolon_joined(engine, cfg, req) -> None:
    card = engine.evaluate(req(blockers=("export controls", "patient data")), cfg)
    assert card["verdict"] == "NO-GO" and card["gate_detail"]["risk"] == "export controls;patient data"
    assert card["gates"]["risk"] == "fail" and card["gates"]["duplicate"] == "skipped"


def test_g4_duplicate_waived_at_differentiation_3_inclusive(engine, cfg, req) -> None:
    card = engine.evaluate(req(dups=("Rival",), scores={"differentiation": 3.0}), cfg)
    assert card["gates"]["duplicate"] == "pass" and card["verdict"] in ("GO", "PIVOT")


def test_g4_fails_at_2_99(engine, cfg, req) -> None:
    card = engine.evaluate(req(dups=("Rival", "Other"), scores={"differentiation": 2.99}), cfg)
    assert card["verdict"] == "NO-GO" and card["gate_detail"]["duplicate"] == "Rival;Other"
    assert card["gates"]["duplicate"] == "fail"


def test_g4_not_triggered_without_duplicates(engine, cfg, req) -> None:
    assert engine.evaluate(req(scores={"differentiation": 0.5}), cfg)["gates"]["duplicate"] == "pass"


@pytest.mark.parametrize(
    ("kwargs", "failed"),
    [
        ({"effort": 999, "dups": ("X",), "scores": {"differentiation": 1.0}}, "feasibility"),  # G2 and G4 -> G2 only
        ({"n_sources": 1, "effort": 999}, "evidence"),  # G1 and G2 -> G1 only
        ({"blockers": ("law",), "dups": ("X",), "scores": {"differentiation": 1.0}}, "risk"),  # G3 and G4 -> G3 only
    ],
)
def test_gate_order_first_failure_decides(engine, cfg, req, kwargs, failed) -> None:
    card = engine.evaluate(req(**kwargs), cfg)
    names = ["evidence", "feasibility", "risk", "duplicate"]
    position = names.index(failed)
    assert card["gates"][failed] == "fail"
    assert all(card["gates"][n] == "pass" for n in names[:position])
    assert all(card["gates"][n] == "skipped" for n in names[position + 1 :])
    assert list(card["gate_detail"]) == [failed]
