"""Shared fixtures for the M11 suite. The service package is loaded as `m11` so several services can have a `src/` package."""

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "services" / "verdict" / "src"
for p in (str(ROOT),):
    if p not in sys.path:
        sys.path.insert(0, p)

if "m11" not in sys.modules:
    spec = importlib.util.spec_from_file_location("m11", SRC / "__init__.py", submodule_search_locations=[str(SRC)])
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["m11"] = module
    spec.loader.exec_module(module)

from m11 import config as m11_config  # noqa: E402
from m11 import engine as m11_engine  # noqa: E402
from m11.main import create_app  # noqa: E402

DIMS = m11_config.DIMS
BASE = {"demand_pain": 3.5, "competition": 2.0, "differentiation": 3.0, "feasibility": 4.0, "risk": 3.5, "learning": 4.5}


def make_req(
    scores: dict[str, Any] | None = None,
    conf: Any = 0.7,
    confs: dict[str, Any] | None = None,
    goal: str = "portfolio",
    n_sources: int = 5,
    n_platforms: int = 2,
    effort: Any = 10,
    hours_per_week: Any = 10,
    weeks: Any = 12,
    team: int = 1,
    blockers: tuple[str, ...] = (),
    dups: tuple[str, ...] = (),
    objections: tuple[tuple[str, bool], ...] = (),
    abstain: tuple[str, ...] = (),
) -> dict[str, Any]:
    values = {**BASE, **(scores or {})}
    rows = []
    for d in DIMS:
        gone = d in abstain
        rows.append(
            {
                "dimension": d,
                "score": None if gone else values[d],
                "confidence": (confs or {}).get(d, 0 if gone else conf),
                "evidence_ids": [] if gone else ["card_00a1#c1"],
                "features": {},
                "reason": "test",
                "rubric_version": f"{d}@v1",
                "model": "test@v1",
                "abstained": gone,
            }
        )
    return {
        "idea_id": "idea_1",
        "version": 1,
        "run_id": "run_1",
        "profile": {
            "user_id": "u1",
            "hours_per_week": hours_per_week,
            "weeks_available": weeks,
            "team_size": team,
            "compute": "laptop",
            "goal": goal,
        },
        "scores": rows,
        "gate_inputs": {
            "n_sources": n_sources,
            "n_platforms": n_platforms,
            "estimated_effort_hours": effort,
            "risk_blockers": list(blockers),
            "duplicate_products": [{"name": n, "card_id": "card_00b1"} for n in dups],
        },
        "objections": [{"dimension": d, "claim_id": f"c{i}", "accepted": a} for i, (d, a) in enumerate(objections)],
    }


@pytest.fixture(scope="session")
def cfg() -> Any:
    return m11_config.load_config(ROOT / "config")


@pytest.fixture(scope="session")
def engine() -> Any:
    return m11_engine


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(create_app(ROOT / "config"))


@pytest.fixture(scope="session")
def req() -> Any:
    return make_req
