import json
from collections import Counter
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from services.gateway.src.clients import Backends
from services.gateway.src.main import create_app

PASSWORD = "example test password"


class Limits:
    def __init__(self):
        self.counts = Counter()
        self.streams_allowed = True

    async def ping(self):
        return True

    async def take(self, scope, subject, size):
        key = (scope, subject)
        self.counts[key] += 1
        return 0 if self.counts[key] <= size else 1

    async def acquire_stream(self, user_id, lease):
        return self.streams_allowed

    async def renew_stream(self, user_id, lease):
        return True

    async def release_stream(self, user_id, lease):
        pass


@pytest.fixture()
def gateway():
    calls = []
    users = {}
    limits = Limits()

    def upstream(request):
        calls.append(request)
        path = request.url.path
        if path == "/ready":
            return httpx.Response(200, json={"ready": True})
        if path == "/users" and request.method == "POST":
            user = json.loads(request.content)
            if user["email"] in users:
                return httpx.Response(409, json={"error": {"code": "EMAIL_EXISTS", "message": "Email is already registered"}})
            users[user["email"]] = {**user, "user_id": "u_test"}
            return httpx.Response(201, json={"user_id": "u_test", "email": user["email"]})
        if path == "/users":
            user = users.get(request.url.params["email"])
            return httpx.Response(200, json=user) if user else httpx.Response(404)
        if path == "/profiles/u_test":
            return httpx.Response(200, json={"user_id": "u_test", "profile_version": 2})
        if path == "/run":
            return httpx.Response(202, json={"run_id": "run_1", "idea_id": "idea_1", "version": 1})
        if path == "/run/run_1/events":
            assert request.headers["Last-Event-ID"] == "3"
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, content=b"id: 4\nevent: run_finished\ndata: {}\n\n")
        if path == "/run/run_other":
            assert request.url.params["user_id"] == "u_test"
            return httpx.Response(403, json={"error": {"code": "FORBIDDEN", "message": "This run belongs to another user"}})
        return httpx.Response(404)

    @contextmanager
    def start():
        backends = Backends("http://persistence", "http://orchestrator", transport=httpx.MockTransport(upstream))
        with TestClient(create_app(backends, limits, "x" * 40)) as client:
            yield client, calls, limits

    return start


def auth(client):
    response = client.post("/auth/register", json={"email": "person@example.org", "password": PASSWORD})
    assert response.status_code == 201, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_account_profile_and_validation(gateway):
    with gateway() as (client, calls, _):
        headers = auth(client)
        assert b"$argon2id$" in calls[0].content and PASSWORD.encode() not in calls[0].content
        assert client.get("/profile").status_code == 401
        assert client.get("/profile", headers=headers).json()["profile_version"] == 2
        assert client.post("/auth/login", json={"email": "Person@example.org", "password": PASSWORD}).status_code == 200
        assert client.post("/auth/login", json={"email": "person@example.org", "password": PASSWORD + "x"}).status_code == 401
        duplicate = client.post("/auth/register", json={"email": "person@example.org", "password": PASSWORD})
        assert duplicate.status_code == 409
        invalid = client.post("/validate", headers=headers, json={"idea_text": "short", "extra": 1})
        assert invalid.status_code == 422 and invalid.json()["error"]["code"] == "VALIDATION_ERROR"
        assert invalid.headers["X-Request-Id"] == invalid.json()["error"]["request_id"]
        assert client.put("/profile", headers=headers, json={"user_id": "u_other"}).status_code == 422
        assert client.post("/validate", headers=headers, content=b"x" * 65537).status_code == 413


def test_run_ownership_rate_limit_and_sse_resume(gateway):
    with gateway() as (client, calls, limits):
        headers = auth(client)
        for _ in range(10):
            response = client.post("/validate", headers=headers, json={"idea_text": "Build a CSV export tool for student teams."})
            assert response.status_code == 202, response.text
            assert response.headers["X-Run-Id"] == "run_1"
        limited = client.post("/validate", headers=headers, json={"idea_text": "Build a CSV export tool for student teams."})
        assert limited.status_code == 429 and limited.headers["Retry-After"] == "1"
        assert client.get("/runs/run_other", headers=headers).status_code == 403
        event = client.get("/runs/run_1/events", headers={**headers, "Last-Event-ID": "3"})
        assert event.status_code == 200 and event.text.startswith("id: 4\nevent: run_finished")
        limits.streams_allowed = False
        assert client.get("/runs/run_1/events", headers=headers).status_code == 429
        assert {request.url.host for request in calls} == {"orchestrator", "persistence"}
        assert 'http_requests_total{service="gateway",route="/validate",status="202"} 10' in client.get("/metrics").text
