"""HTTP contract: probes, errors, determinism (byte-identical), schema, ConfigMap validation, thin-slice bridge."""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[3]


def test_probes(client) -> None:
    assert client.get("/health").json() == {"status": "ok", "service": "verdict"}
    ready = client.get("/ready")
    assert ready.status_code == 200 and ready.json()["versions"] == {"rubrics": "r1", "profile_weights": "w1"}


def test_ready_fails_when_the_configmap_is_invalid(tmp_path) -> None:
    from m11.main import create_app

    (tmp_path / "weights.yaml").write_text("version: w1\npresets: {startup: {}}\n", encoding="utf-8")
    bad = TestClient(create_app(tmp_path))
    assert bad.get("/ready").status_code == 503 and bad.get("/ready").json()["error"]["code"] == "CONFIG_INVALID"
    assert bad.get("/health").status_code == 200  # alive, but not ready
    assert bad.post("/verdict", json={}).status_code == 503


@pytest.mark.parametrize("patch", [("T_go: 70", "T_go: 40"), ("floor: 1.5", "floor: 9")])
def test_ready_rejects_insane_thresholds(tmp_path, patch) -> None:
    from m11.main import create_app

    for name in ("weights.yaml", "thresholds.yaml", "rubric_versions.yaml"):
        text = (ROOT / "config" / name).read_text(encoding="utf-8").replace(*patch)
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert TestClient(create_app(tmp_path)).get("/ready").status_code == 503


def test_ready_rejects_weights_that_do_not_sum_to_100(tmp_path) -> None:
    from m11.main import create_app

    for name in ("weights.yaml", "thresholds.yaml", "rubric_versions.yaml"):
        text = (ROOT / "config" / name).read_text(encoding="utf-8").replace("risk: 10, learning: 20}", "risk: 10, learning: 21}", 1)
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert TestClient(create_app(tmp_path)).get("/ready").status_code == 503


def test_ten_identical_requests_give_identical_bytes(client, req) -> None:
    bodies = {client.post("/verdict", json=req()).content for _ in range(10)}
    assert len(bodies) == 1
    text = next(iter(bodies)).decode("utf-8")
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":"), ensure_ascii=False)  # canonical form


def test_output_is_identical_across_hash_seeds(req) -> None:
    probe = textwrap.dedent(
        f"""
        import importlib.util, json, sys
        sys.path.insert(0, {str(ROOT)!r})
        src = {str(ROOT / "services/verdict/src")!r}
        spec = importlib.util.spec_from_file_location("m11", src + "/__init__.py", submodule_search_locations=[src])
        mod = importlib.util.module_from_spec(spec); sys.modules["m11"] = mod; spec.loader.exec_module(mod)
        from fastapi.testclient import TestClient
        from pathlib import Path
        from m11.main import create_app
        body = json.loads(sys.stdin.read())
        sys.stdout.write(TestClient(create_app(Path({str(ROOT / "config")!r}))).post("/verdict", json=body).text)
        """
    )
    outputs = set()
    for seed in ("1", "2", "random"):
        done = subprocess.run(
            [sys.executable, "-I", "-c", probe],
            input=json.dumps(req()),
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
            check=True,
        )
        outputs.add(done.stdout)
    assert len(outputs) == 1


def test_response_satisfies_the_frozen_verdict_contract(client, req) -> None:
    """No jsonschema dependency (requirements-dev is frozen): the pydantic model is the contract and the JSON file mirrors it."""
    from schemas.models import Verdict

    schema = json.loads((ROOT / "schemas/json/Verdict.schema.json").read_text(encoding="utf-8"))
    assert schema == Verdict.model_json_schema()  # the exported file is current
    for body in (req(), req(n_sources=1), req(effort=999), req(conf=0.3, n_sources=3)):
        card = client.post("/verdict", json=body).json()
        assert set(schema["required"]) <= set(card)
        assert Verdict.model_validate(card).model_dump(mode="json") == card
        assert card["verdict"] in schema["$defs"]["VerdictValue"]["enum"]


def test_verdict_enum_rejects_borderline() -> None:
    from pydantic import ValidationError

    from schemas.models import VerdictValue

    assert "BORDERLINE" not in [v.value for v in VerdictValue]
    with pytest.raises(ValidationError):
        from schemas.models import Verdict

        Verdict.model_validate({"verdict": "BORDERLINE"})


def test_request_cannot_send_weights(client, req) -> None:
    r = client.post("/verdict", json={**req(), "weights": {"demand_pain": 100}})
    assert r.status_code == 422 and r.json()["error"]["code"] == "WEIGHTS_INVALID"


def test_evidence_is_required_or_the_scorer_must_abstain(client, req) -> None:
    body = req()
    body["scores"][1]["evidence_ids"] = []
    r = client.post("/verdict", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "EVIDENCE_REQUIRED"


def test_six_distinct_dimensions_are_required(client, req) -> None:
    body = req()
    body["scores"] = body["scores"][:5]
    assert client.post("/verdict", json=body).json()["error"]["code"] == "DIMENSIONS_INCOMPLETE"
    body = req()
    body["scores"][5]["dimension"] = "risk"
    assert client.post("/verdict", json=body).json()["error"]["code"] == "DIMENSIONS_INCOMPLETE"


def test_contract_violations_use_the_error_envelope(client, req) -> None:
    body = req()
    body["profile"]["goal"] = "world_domination"
    r = client.post("/verdict", json=body)
    assert r.status_code == 422
    error = r.json()["error"]
    assert error["code"] == "VALIDATION_ERROR" and set(error) == {"code", "message", "request_id", "details"}
    assert client.post("/verdict", content=b"not json").json()["error"]["code"] == "VALIDATION_ERROR"


def test_decimal_numbers_are_exact_in_the_response(client, req) -> None:
    body = req(scores={"competition": 2.3, "risk": 3.1})
    card = client.post("/verdict", json=body).json()
    assert next(s for s in card["scores"] if s["dimension"] == "competition")["score"] == 2.3


# ------------------------------------------------------------------ thin-slice bridge (remove with thin_slice_compat.py)


def test_thin_slice_body_still_works_until_the_real_orchestrator_lands(client) -> None:
    legacy = {
        "goal": "portfolio",
        "scores": {"demand_pain": 3.5, "competition": 2.0, "differentiation": 3.0, "feasibility": 4.0, "risk": 3.5, "learning": 4.5},
    }
    card = client.post("/verdict", json=legacy).json()
    assert card["verdict"] == "GO" and abs(card["score"] - 70.5) < 0.05
    assert card["scores"][0]["model"] == "stub@thin-slice"  # placeholder values are visible, never disguised


def test_real_requests_never_take_the_bridge(client, req) -> None:
    card = client.post("/verdict", json=req()).json()
    assert card["scores"][0]["model"] == "test@v1"
