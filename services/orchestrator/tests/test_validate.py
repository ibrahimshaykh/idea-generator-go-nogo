import json
import time
from copy import deepcopy
from pathlib import Path

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from schemas.models import DIMENSIONS
from services.ideation.src.debate import Debate
from services.ideation.src.main import app as ideation_app
from services.orchestrator.src.main import create_app
from services.orchestrator.src.state import COUNTERS, Run
from services.orchestrator.src.transport import Backends
from services.orchestrator.src.workflow import Workflow
from services.scouts.src.main import app as scouts_app
from services.scouts.src.scout import Scout
from services.scouts.tests.test_scouts import MemoryCircuit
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
        "quote": "Students ask for an offline habit tracker.", "retrieved_at": "2026-12-03T00:00:00Z",
    }
    hn = {**evidence, "card_id": "card_abce", "evidence_id": "card_abce#c0", "source": "hackernews"}
    dev = {**evidence, "card_id": "card_abcf", "evidence_id": "card_abcf#c0", "source": "devto"}
    submitted_text = "An offline-first habit tracker for students. It records daily routines, reminders, streaks and weekly charts."
    cache = {}
    latest = {"text": submitted_text, "version": 1}
    profile = {"version": 1}
    scores = [
        {"dimension": dim, "score": 4, "confidence": 0.8, "reason": "Fixture evidence",
         "evidence_ids": [item["evidence_id"] for item in (evidence, hn, dev)],
         "rubric_version": f"{dim}@v1", "model": "test-rules"}
        for dim in DIMENSIONS
    ]

    async def mock(request):
        path = request.url.path
        calls.append((request.method, path))
        body = json.loads(request.content) if request.content else {}
        if request.url.host == "verdict":
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=m11), base_url="http://verdict") as client:
                return await client.post(path, json=body)
        if path == "/profiles/u_1":
            return httpx.Response(200, json={
                "user_id": "u_1", "profile_version": profile["version"], "hours_per_week": 10, "weeks_available": 10, "team_size": 1,
                "compute": "laptop", "goal": "portfolio",
            })
        if path == "/ideas":
            return httpx.Response(201, json={"idea_id": "idea_1", "version": 1})
        if path == "/ideas/idea_1/versions":
            if not body.get("reuse_unchanged") or body["text"] != latest["text"]:
                latest.update(text=body["text"], version=latest["version"] + 1)
            return httpx.Response(201, json={"idea_id": "idea_1", "version": latest["version"]})
        if path == "/search":
            source = body.get("filters", {}).get("source")
            return httpx.Response(200, json={"items": {
                ("devto",): [dev], ("hackernews",): [hn, hn], ("github",): [evidence], (): [evidence],
            }[tuple(source or [])]})
        if path == "/validate-idea":
            received = body["evidence"]
            gates = {
                "n_sources": len({item["card_id"] for item in received}),
                "n_platforms": len({item["source"] for item in received}),
                "estimated_effort_hours": 35, "risk_blockers": [], "duplicate_products": [],
            }
            return httpx.Response(200, json={"scores": scores, "gate_inputs": gates})
        if path == "/score-one":
            return httpx.Response(200, json={"scores": [score for score in scores if score["dimension"] == body["dimension"]]})
        if path == "/verdicts" and request.method == "POST":
            original.update(body["card"])
            return httpx.Response(201, json=original)
        if path == "/verdicts":
            return httpx.Response(200, json=original)
        if path.startswith("/cache"):
            if request.method == "PUT":
                cache[path] = body
                return httpx.Response(204)
            return httpx.Response(200, json=cache[path]) if path in cache else httpx.Response(404)
        return httpx.Response(404)

    backends = Backends(
        {name: f"http://{name}" for name in ("persistence", "kb", "verdict", "validators")},
        policy["timeouts_s"], policy["retries"]["max"], transport=httpx.MockTransport(mock),
    )
    app = create_app(Workflow(MemoryRuns(), backends, policy, "r1", "w1"))
    with TestClient(app) as client:
        payload = {"kind": "validate", "user_id": "u_1", "payload": {"idea_text": submitted_text}}
        validate = run_to_completion(client, payload)
        assert validate["status"] == "done", client.get(f"/run/{validate['run_id']}/events", params={"user_id": "u_1"}).text
        assert validate["result"]["verdict"] == "GO"
        assert validate["result"]["score"] == 80
        assert {item["evidence_id"] for item in validate["result"]["evidence"]} == set(scores[0]["evidence_ids"])
        assert len(validate["result"]["evidence"]) == 3
        run_id = validate["run_id"]
        assert client.get(f"/run/{run_id}", params={"user_id": "u_2"}).status_code == 403
        events = client.get(f"/run/{run_id}/events", params={"user_id": "u_1"}, headers={"Last-Event-ID": "1"})
        assert events.status_code == 200 and "event: run_finished" in events.text
        assert "event: run_started" not in events.text
        payload["payload"]["idea_id"] = "idea_1"
        cached = run_to_completion(client, payload)
        assert cached["status"] == "done"
        assert cached["result"]["version"] == 1
        assert cached["result"]["scores"] == validate["result"]["scores"]
        cached_events = client.get(f"/run/{cached['run_id']}/events", params={"user_id": "u_1"}).text
        assert '"cache_hit":true' in cached_events
        assert calls.count(("POST", "/validate-idea")) == 1
        profile["version"] = 2
        refreshed = run_to_completion(client, payload)
        assert refreshed["status"] == "done" and refreshed["result"]["version"] == 1
        assert calls.count(("POST", "/validate-idea")) == 2
        payload["payload"]["title"] = "A different title"
        retitled = run_to_completion(client, payload)
        assert retitled["status"] == "done" and retitled["result"]["version"] == 1
        assert calls.count(("POST", "/validate-idea")) == 3
        whatif = run_to_completion(client, {"kind": "whatif", "user_id": "u_1", "payload": {
            "idea_id": "idea_1", "apply": {"dimension": "competition", "new_score": 3},
        }})
        assert whatif["status"] == "done", client.get(f"/run/{whatif['run_id']}/events", params={"user_id": "u_1"}).text
        assert whatif["result"]["version"] == 2
        assert next(s["score"] for s in whatif["result"]["scores"] if s["dimension"] == "competition") == 3
        assert calls.count(("POST", "/score-one")) == 1
        payload["payload"]["idea_text"] += " It also exports a report."
        edited = run_to_completion(client, payload)
        assert edited["status"] == "done" and edited["result"]["version"] == 3
        assert calls.count(("POST", "/validate-idea")) == 4


@pytest.mark.parametrize(("counter", "cap", "expected"), [
    ("steps", "max_steps", "steps"),
    ("pages", "max_pages", "pages"),
    ("cost_micro_usd", "max_cost_usd", "cost"),
])
def test_validate_stops_when_a_run_budget_is_exhausted(counter, cap, expected, monkeypatch):
    policy = yaml.safe_load(Path("config/budgets.yaml").read_text(encoding="utf-8"))
    policy["validate"][cap] = 0
    policy["approval_required_above_usd"] = 1
    policy["deep_search_estimate_usd"] = 0
    store = MemoryRuns()
    calls = []

    async def fetch(request):
        body = json.loads(request.content)
        # Tools handles the page or cost rejection using the same run ID.
        assert request.headers["X-Run-Id"] == body["run_id"]
        if counter == "pages":
            assert policy["validate"]["max_pages"] == 0
        else:
            assert counter == "cost_micro_usd" and policy["validate"]["max_cost_usd"] == 0
        return httpx.Response(402, json={"error": {"code": "BUDGET_EXCEEDED", "message": f"Run reached its {expected} cap"}})

    circuit = MemoryCircuit()
    scout = Scout("http://tools", "http://kb", circuit, transport=httpx.MockTransport(fetch))
    monkeypatch.setattr(scouts_app.state, "scout", scout, raising=False)

    async def mock(request):
        path = request.url.path
        calls.append(path)
        if path == "/profiles/u_1":
            return httpx.Response(200, json={
                "user_id": "u_1", "profile_version": 1, "hours_per_week": 10, "weeks_available": 10, "team_size": 1,
                "compute": "laptop", "goal": "portfolio",
            })
        if path == "/ideas":
            return httpx.Response(201, json={"idea_id": "idea_1", "version": 1})
        if path.startswith("/cache/"):
            return httpx.Response(404)
        if path == "/search":
            return httpx.Response(200, json={"items": []})
        if path == "/scout":
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=scouts_app), base_url="http://scouts") as client:
                return await client.post(path, content=request.content)
        raise AssertionError(f"Unexpected call: {path}")

    urls = {name: f"http://{name}" for name in ("persistence", "kb", "validators")}
    if counter in {"pages", "cost_micro_usd"}:
        urls["scouts"] = "http://scouts"
    backends = Backends(urls, policy["timeouts_s"], policy["retries"]["max"], transport=httpx.MockTransport(mock))
    app = create_app(Workflow(store, backends, policy, "r1", "w1"))
    with TestClient(app) as client:
        try:
            run = run_to_completion(client, {"kind": "validate", "user_id": "u_1", "payload": {
                "idea_text": "An offline planner for student teams.", "title": "Offline planner",
            }})
            assert run["status"] == "stopped_budget"
            errors = [event["data"] for event in store.runs[run["run_id"]].events if event["event"] == "error"]
            assert errors == [{"code": "BUDGET_EXCEEDED", "message": f"Run reached its {expected} cap"}]
            assert "/validate-idea" not in calls
            assert not circuit.failures
        finally:
            client.portal.call(scout.close)


def test_discover_stops_at_tokens_cap_before_calling_model(monkeypatch):
    policy = yaml.safe_load(Path("config/budgets.yaml").read_text(encoding="utf-8"))
    policy["discover"]["max_tokens"] = 0
    store = MemoryRuns()

    def model(request):
        raise AssertionError(f"Unexpected model call: {request.url}")

    async def mock(request):
        path = request.url.path
        if path == "/profiles/u_1":
            return httpx.Response(200, json={
                "user_id": "u_1", "profile_version": 1, "hours_per_week": 10, "weeks_available": 10, "team_size": 1,
                "compute": "laptop", "goal": "portfolio",
            })
        if path == "/niches":
            return httpx.Response(200, json={"niches": []})
        if path == "/gaps":
            return httpx.Response(200, json={"gaps": [{
                "gap_id": "gap_1", "niche": "student-tools", "description": "Students asked for offline exports",
                "evidence_ids": ["card_abcd#c0"],
            }]})
        if path == "/debate":
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=ideation_app), base_url="http://ideation") as client:
                return await client.post(path, content=request.content)
        raise AssertionError(f"Unexpected call: {path}")

    backends = Backends(
        {name: f"http://{name}" for name in ("persistence", "analyst", "ideation")}, policy["timeouts_s"],
        policy["retries"]["max"], transport=httpx.MockTransport(mock),
    )
    workflow = Workflow(store, backends, policy, "r1", "w1")
    limits = workflow.limits(Run("run_test", "u_1", "discover", {}))
    debate = Debate("http://kb", None, "http://model", (store, limits), transport=httpx.MockTransport(model))
    monkeypatch.setattr(ideation_app.state, "debate", debate, raising=False)
    with TestClient(create_app(workflow)) as client:
        try:
            run = run_to_completion(client, {"kind": "discover", "user_id": "u_1", "payload": {}})
            assert run["status"] == "stopped_budget"
            errors = [event["data"] for event in store.runs[run["run_id"]].events if event["event"] == "error"]
            assert errors == [{"code": "BUDGET_EXCEEDED", "message": "Discover reached the tokens cap"}]
        finally:
            client.portal.call(debate.close)


@pytest.mark.parametrize(("decision", "cost"), [("approved", 0.21), ("declined", 0.0)])
def test_approved_deep_search_is_charged_to_the_run_cost(decision, cost):
    policy = yaml.safe_load(Path("config/budgets.yaml").read_text(encoding="utf-8"))
    policy["deep_search_estimate_usd"] = 0.21

    def mock(request):
        if request.url.path == "/scout":
            return httpx.Response(200, json={})
        return httpx.Response(200, json={"items": []})

    urls = {name: f"http://{name}" for name in ("persistence", "kb", "scouts")}
    backends = Backends(urls, policy["timeouts_s"], policy["retries"]["max"], transport=httpx.MockTransport(mock))
    work = Workflow(MemoryRuns(), backends, policy, "r1", "w1")
    run = Run("run_1", "u_1", "validate", {}, phase="evidence")
    run.context = {"idea": {"text": "An offline planner.", "title": "Planner"}, "evidence": [], "deep_search": decision}
    import asyncio
    assert asyncio.run(work.search_deep(run)) is True
    assert run.spent["cost_micro_usd"] / 1_000_000 == cost
