"""Tuning tools: deterministic, dangerous-GO counter, kappa, schema and coverage of the labelled set."""

import json
from pathlib import Path

import pytest

from jobs.evaluation import labelled_tools as lt
from jobs.evaluation import tune_thresholds as tt

ROOT = Path(__file__).resolve().parents[3]


def test_dangerous_go_counter_on_synthetic_matrix():
    pairs = [("NO-GO", "GO")] * 2 + [("GO", "GO")] * 3 + [("GO", "PIVOT")] + [("NO-GO", "NO-GO")]
    m = tt.metrics(pairs)
    assert m["dangerous_go"] == 2 and m["missed_go"] == 1 and m["n"] == 7
    assert m["confusion_matrix"]["NO-GO"]["GO"] == 2
    assert m["agreement"] == pytest.approx(4 / 7)


def test_kappa():
    assert lt.cohen_kappa(["GO", "NO-GO"], ["GO", "NO-GO"]) == 1.0
    assert lt.cohen_kappa(["GO", "GO", "NO-GO", "NO-GO"], ["GO", "NO-GO", "GO", "NO-GO"]) == pytest.approx(0.0)


def test_labelled_ideas_schema_and_coverage():
    rows = [json.loads(x) for x in (ROOT / "eval/labelled/ideas.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) >= 40 and all(r["idea_id"].startswith("lab_") for r in rows)
    assert len({r["idea_id"] for r in rows}) == len(rows)
    intent = json.loads((ROOT / "eval/labelled/design_intent.json").read_text())
    kinds = [v["design_intent"] for v in intent.values()]
    assert kinds.count("clear_go") >= 10 and kinds.count("thin_evidence") >= 8 and kinds.count("borderline") >= 8
    assert sum(k.startswith("gate_") for k in kinds) >= 3 and sum(k in ("no_go",) or k.startswith("gate_") for k in kinds) >= 10
    assert sum(k == "pair_low_hours" for k in kinds) >= 4


def test_no_labelled_id_in_finetune_data():
    ids = set((ROOT / "eval/labelled/idea_ids.txt").read_text().split())
    meta = (ROOT / "jobs/finetune/data/meta.jsonl").read_text(encoding="utf-8")
    assert not any(i in meta for i in ids)


def _body(scores, n_sources=5, n_platforms=2, effort=10, goal="portfolio"):
    dims = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
    return {
        "idea_id": "x",
        "version": 1,
        "run_id": "r",
        "profile": {"user_id": "u", "hours_per_week": 10, "weeks_available": 12, "team_size": 1, "compute": "laptop", "goal": goal},
        "scores": [
            {
                "dimension": d,
                "score": s,
                "confidence": 0.8,
                "evidence_ids": ["card_1#c1"],
                "features": {},
                "reason": "t",
                "rubric_version": f"{d}@v1",
                "model": "t",
                "abstained": False,
            }
            for d, s in zip(dims, scores)
        ],
        "gate_inputs": {
            "n_sources": n_sources,
            "n_platforms": n_platforms,
            "estimated_effort_hours": effort,
            "risk_blockers": [],
            "duplicate_products": [],
        },
    }


def test_tuning_is_deterministic(tmp_path):
    bodies, human = {}, []
    good, bad = [4, 4, 4, 4, 4, 4], [1, 1, 1, 1, 1, 1]
    for k in range(12):
        bodies[f"lab_{k:03d}"] = _body(good if k % 2 == 0 else bad)
        human.append({"idea_id": f"lab_{k:03d}", "human_verdict": "GO" if k % 2 == 0 else "NO-GO"})
    (tmp_path / "s.json").write_text(json.dumps(bodies))
    (tmp_path / "l.jsonl").write_text("".join(json.dumps(h) + "\n" for h in human))
    a = tt.run(tmp_path / "s.json", tmp_path / "l.jsonl", 42, tmp_path / "o")
    b = tt.run(tmp_path / "s.json", tmp_path / "l.jsonl", 42, tmp_path / "o")
    assert a == b and a["after_all"]["dangerous_go"] == 0 and a["after_all"]["agreement"] == 1.0
    assert (tmp_path / "o" / "before.json").exists() and (tmp_path / "o" / "after.json").exists()
