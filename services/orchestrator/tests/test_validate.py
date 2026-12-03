import json
import time
from copy import deepcopy
from pathlib import Path

import httpx
import yaml
from fastapi.testclient import TestClient

from schemas.models import DIMENSIONS
from services.orchestrator.src.main import create_app
from services.orchestrator.src.state import COUNTERS
from services.orchestrator.src.transport import Backends
from services.orchestrator.src.workflow import Workflow
from services.verdict.src.main import create_app as verdict_app


class MemoryRuns:
    def __init__(self):
        self.runs = {}
        self.spent = {}

    async def close(self):
        pass

    async def save(self, run):
        self.runs[run.run_id] = deepcopy(run)

    async def load(self, run_id):
        return deepcopy(self.runs.get(run_id))

    async def reserve(self, run_id, limits, amount):
        spent = self.spent.setdefault(run_id, dict.fromkeys(COUNTERS, 0))
        for key in COUNTERS:
            if spent[key] + amount.get(key, 0) > limits[key]:
                return spent.copy(), key
        for key, value in amount.items():
            spent[key] += value
        return spent.copy(), None


def run_to_completion(client, payload):
    response = client.post("/run", json=payload)
    assert response.status_code == 202, response.text
    run_id = response.json()["run_id"]
    for _ in range(120):
        result = client.get(f"/run/{run_id}", params={"user_id": payload["user_id"]}).json()
        if result["status"] != "running":
            return result
        time.sleep(0.025)
    raise AssertionError("Run did not complete")


def test_validate_and_whatif_use_real_m11_and_one_rescore():
    original = {}
    calls = []
    policy = yaml.safe_load(Path("config/budgets.yaml").read_text(encoding="utf-8"))
    m11 = verdict_app(Path("config"))
    evidence = {
        "card_id": "card_abcd", "evidence_id": "card_abcd#c0", "source": "github", "url": "https://example.org",
        "quote": "Student teams repeatedly ask for CSV exports.", "retrieved_at": "2026-12-03T00:00:00Z",
    }
    scores = [
        {"dimension": dim, "score": 4, "confidence": 0.8, "reason": "Fixture evidence", "evidence_ids": [evidence["evidence_id"]],
         "rubric_version": f"{dim}@v1", "model": "test-rules"}
        for dim in DIMENSIONS
    ]
    gates = {"n_sources": 5, "n_platforms": 2, "estimated_effort_hours": 35, "risk_blockers": [], "duplicate_products": []}

    async def mock(request):
        path = request.url.path
        calls.append((request.method, path))
        body = json.loads(request.content) if request.content else {}
        if request.url.host == "verdict":
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=m11), base_url="http://verdict") as client:
                return await client.post(path, json=body)
        if path == "/profiles/u_1":
            return httpx.Response(200, json={
                "user_id": "u_1", "profile_version": 1, "hours_per_week": 10, "weeks_available": 10, "team_size": 1,
                "compute": "laptop", "goal": "portfolio",
            })
        if path == "/ideas":
            return httpx.Response(201, json={"idea_id": "idea_1", "version": 1})
        if path == "/ideas/idea_1/versions":
            return httpx.Response(201, json={"idea_id": "idea_1", "version": 2})
        if path == "/search":
            return httpx.Response(200, json={"items": [evidence]})
        if path == "/validate-idea":
            return httpx.Response(200, json={"scores": scores, "gate_inputs": gates})
        if path == "/score-one":
            return httpx.Response(200, json={"scores": [score for score in scores if score["dimension"] == body["dimension"]]})
        if path == "/verdicts" and request.method == "POST":
            original.update(body["card"])
            return httpx.Response(201, json=original)
        if path == "/verdicts":
            return httpx.Response(200, json=original)
        if path.startswith("/cache"):
            return httpx.Response(204 if request.method == "PUT" else 404)
        return httpx.Response(404)

    backends = Backends(
        {name: f"http://{name}" for name in ("persistence", "kb", "verdict", "validators")},
        policy["timeouts_s"], policy["retries"]["max"], transport=httpx.MockTransport(mock),
    )
    app = create_app(Workflow(MemoryRuns(), backends, policy, "r1", "w1"))
    with TestClient(app) as client:
        validate = run_to_completion(client, {"kind": "validate", "user_id": "u_1", "payload": {
            "idea_text": "A CSV export tool for student teams.",
        }})
        assert validate["status"] == "done", client.get(f"/run/{validate['run_id']}/events", params={"user_id": "u_1"}).text
        assert validate["result"]["verdict"] == "GO"
        assert validate["result"]["score"] == 80
        run_id = validate["run_id"]
        assert client.get(f"/run/{run_id}", params={"user_id": "u_2"}).status_code == 403
        events = client.get(f"/run/{run_id}/events", params={"user_id": "u_1"}, headers={"Last-Event-ID": "1"})
        assert events.status_code == 200 and "event: run_finished" in events.text
        assert "event: run_started" not in events.text
        whatif = run_to_completion(client, {"kind": "whatif", "user_id": "u_1", "payload": {
            "idea_id": "idea_1", "apply": {"dimension": "competition", "new_score": 3},
        }})
        assert whatif["status"] == "done", client.get(f"/run/{whatif['run_id']}/events", params={"user_id": "u_1"}).text
        assert whatif["result"]["version"] == 2
        assert next(s["score"] for s in whatif["result"]["scores"] if s["dimension"] == "competition") == 3
        assert calls.count(("POST", "/search")) == 1
        assert calls.count(("POST", "/validate-idea")) == 1
        assert calls.count(("POST", "/score-one")) == 1
