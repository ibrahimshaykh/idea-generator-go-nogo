"""Thin-slice test for the verdict STUB. Replaced by the real M11 test-suite (harness/15) by Ibrahim (Stream A)."""

import importlib.util
from pathlib import Path

from fastapi.testclient import TestClient

spec = importlib.util.spec_from_file_location("verdict_main", Path(__file__).resolve().parents[1] / "src" / "main.py")
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
client = TestClient(mod.app)

SCORES = {"demand_pain": 3.5, "competition": 2.0, "differentiation": 3.0, "feasibility": 4.0, "risk": 3.5, "learning": 4.5}


def test_description_5_4_base_case_is_go() -> None:
    r = client.post("/verdict", json={"goal": "portfolio", "scores": SCORES}).json()
    assert abs(r["score"] - 70.5) < 0.05 and r["verdict"] == "GO"


def test_probes() -> None:
    assert client.get("/health").status_code == 200 and client.get("/ready").status_code == 200
