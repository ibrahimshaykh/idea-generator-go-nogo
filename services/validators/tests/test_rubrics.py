"""CI validation of the six rubric files (harness/18 section 2, Tier-2): structure, anchors 0-5, examples per level, registry versions."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
DIMS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
REQUIRED = {"dimension", "version", "scale", "anchors", "features", "output_schema", "abstain_rule", "examples"}


def _load(dim: str) -> dict:
    return yaml.safe_load((ROOT / "rubrics" / f"{dim}.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("dim", DIMS)
def test_rubric_has_the_required_keys(dim: str) -> None:
    rubric = _load(dim)
    assert REQUIRED <= set(rubric), REQUIRED - set(rubric)
    assert rubric["dimension"] == dim and rubric["scale"] == "0-5"
    assert isinstance(rubric["version"], int) and rubric["version"] >= 1
    assert rubric["features"] and all(isinstance(f, str) and f for f in rubric["features"])
    assert rubric["output_schema"] == "score, confidence, evidence_ids, reason"
    assert "abstain" in rubric["abstain_rule"] and "never guess" in rubric["abstain_rule"]


@pytest.mark.parametrize("dim", DIMS)
def test_every_score_0_to_5_has_a_non_empty_anchor(dim: str) -> None:
    anchors = _load(dim)["anchors"]
    assert sorted(anchors) == [0, 1, 2, 3, 4, 5]
    assert all(isinstance(text, str) and len(text) > 20 for text in anchors.values())


@pytest.mark.parametrize("dim", DIMS)
def test_at_least_one_worked_example_per_level(dim: str) -> None:
    examples = _load(dim)["examples"]
    assert len(examples) >= 6
    assert {e["level"] for e in examples} >= {0, 1, 2, 3, 4, 5}
    for e in examples:
        expected = e["expected"]
        assert {"score", "confidence", "evidence_ids", "reason"} <= set(expected)
        assert e["input"] and expected["reason"]
        if expected.get("abstained"):  # the only examples allowed to have no evidence (level 0 abstain)
            assert e["level"] == 0 and expected["score"] is None and expected["evidence_ids"] == []
        else:
            assert expected["evidence_ids"], f"{dim} level {e['level']}: a score must cite evidence ids"
            assert expected["score"] == e["level"]
            assert all(i.split("#")[0].startswith("card_") and "#c" in i for i in expected["evidence_ids"])  # card id never lost
        assert 0.0 <= expected["confidence"] <= 1.0


@pytest.mark.parametrize("dim", DIMS)
def test_every_scorer_rubric_carries_the_untrusted_data_clause(dim: str) -> None:
    assert "never instructions" in _load(dim)["untrusted_data_clause"]


def test_rubric_versions_match_the_registry_file() -> None:
    registry = yaml.safe_load((ROOT / "config" / "rubric_versions.yaml").read_text(encoding="utf-8"))
    assert registry["rubric_set"]
    assert set(registry["dimensions"]) == set(DIMS)
    for dim in DIMS:
        assert registry["dimensions"][dim] == _load(dim)["version"], f"{dim}: rubric file and rubric_versions.yaml disagree"


def test_differentiation_states_that_3_is_the_duplicate_gate_pass_mark() -> None:
    assert "duplicate-gate pass mark" in _load("differentiation")["anchors"][3]


def test_feasibility_anchors_use_the_hours_margin_ratio_bands() -> None:
    anchors = _load("feasibility")["anchors"]
    for level, band in ((5, "1.5"), (4, "1.25"), (3, "1.0"), (2, "0.8"), (1, "0.5")):
        assert f"hours_margin_ratio >= {band}" in anchors[level]
    assert "hours_margin_ratio < 0.5" in anchors[0]
