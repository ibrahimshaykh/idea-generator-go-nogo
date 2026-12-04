import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from redis import Redis
from sqlalchemy import create_engine, text

from schemas.models import DIMENSIONS
from services.persistence.src.main import create_app
from services.persistence.src.services.cache_keys import verdict_key


@pytest.fixture()
def storage(monkeypatch):
    postgres_url = os.getenv("M2_TEST_DATABASE_URL")
    redis_url = os.getenv("M2_TEST_REDIS_URL")
    if not postgres_url or not redis_url:
        pytest.skip("Set M2_TEST_DATABASE_URL and M2_TEST_REDIS_URL for the storage integration test")
    engine = create_engine(postgres_url)
    schema = f"m2_test_{uuid.uuid4().hex}"
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    separator = "&" if "?" in postgres_url else "?"
    scoped_url = f"{postgres_url}{separator}options=-csearch_path%3D{schema}"
    monkeypatch.setenv("DATABASE_URL", scoped_url)
    monkeypatch.setenv("REDIS_URL", redis_url)
    config = Config("alembic.ini")
    try:
        command.upgrade(config, "heads")
        with engine.connect() as conn:
            check = text("SELECT table_name FROM information_schema.tables WHERE table_schema=:schema")
            assert set(conn.execute(check, {"schema": schema}).scalars()) >= {
                "users", "profiles", "ideas", "idea_versions", "verdicts", "dimension_scores", "approvals", "conversations",
                "traces_index", "niches", "cards", "card_sources", "niche_stats", "ingestion_runs", "chunks", "alembic_version",
            }
        with TestClient(create_app()) as client, Redis.from_url(redis_url) as cache:
            yield client, cache
        command.downgrade(config, "base")
        with engine.connect() as conn:
            assert set(conn.execute(check, {"schema": schema}).scalars()) <= {"alembic_version"}
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        engine.dispose()


def verdict_card(idea_id, version):
    return {
        "idea_id": idea_id, "version": version, "run_id": "run_m2", "verdict": "GO", "stability": "STABLE",
        "score": 80, "confidence": 0.8, "gates": dict.fromkeys(("evidence", "feasibility", "risk", "duplicate"), "pass"),
        "weights": dict(zip(DIMENSIONS, [20, 20, 20, 15, 15, 10])),
        "thresholds": {}, "sensitivity": {"runs": 14, "flipped": 0},
        "versions": {"engine": "m11@v1", "rubrics": "r1", "profile_weights": "w1"},
        "scores": [
            {"dimension": dim, "score": 4, "confidence": 0.8, "evidence_ids": ["card_abcd#c0"], "reason": "fixture",
             "rubric_version": f"{dim}@v1", "model": "test", "abstained": False}
            for dim in DIMENSIONS
        ],
        "evidence": [
            {"card_id": "card_abcd", "evidence_id": "card_abcd#c0", "quote": "Fixture evidence",
             "url": "https://example.org", "source": "github", "retrieved_at": "2026-12-03T00:00:00Z"},
        ],
    }


def test_postgres_and_redis_round_trip(storage):
    client, cache = storage
    assert client.get("/ready").status_code == 200
    password_hash = PasswordHasher().hash("testing password")
    user_response = client.post("/users", json={"email": "M2@example.org", "password_hash": password_hash})
    assert user_response.status_code == 201, user_response.text
    user = user_response.json()
    uid = user["user_id"]
    assert user == {"user_id": uid, "email": "m2@example.org"}
    assert client.get("/users", params={"email": "M2@example.org"}).json()["password_hash"] == password_hash
    assert client.get(f"/users/{uid}").json() == user
    assert client.post("/users", json={"email": "m2@example.org", "password_hash": password_hash}).status_code == 409

    profile = {"user_id": uid, "hours_per_week": 5.5, "weeks_available": 6, "team_size": 1, "compute": "laptop", "goal": "course_project"}
    assert client.put(f"/profiles/{uid}", json=profile).json()["profile_version"] == 1
    assert client.put(f"/profiles/{uid}", json=profile).json()["profile_version"] == 1
    created = client.post("/ideas", json={"user_id": uid, "title": "CSV helper", "text": "Export a CSV."})
    assert created.status_code == 201, created.text
    idea = created.json()["idea_id"]
    key = verdict_key(uid, idea, 1, 1, "r1", "w1", "m11@v1")
    try:
        assert client.put(f"/cache/{key}", json={"value": {"cached": True}, "ttl_s": 60}).status_code == 204
        assert 1 <= cache.ttl(key) <= 60
        assert client.get(f"/cache/{key}").headers["X-Cache"] == "HIT"
        changed = client.put(f"/profiles/{uid}", json={**profile, "team_size": 2})
        assert changed.json()["profile_version"] == 2
        assert client.get(f"/profiles/{uid}").json()["team_size"] == 2
        assert client.get(f"/cache/{key}").headers["X-Cache"] == "MISS"
    finally:
        cache.delete(key)

    versions_path = f"/ideas/{idea}/versions"
    same = {"user_id": uid, "text": "Export a CSV.", "reuse_unchanged": True}
    with ThreadPoolExecutor(max_workers=2) as workers:
        reused = list(workers.map(lambda _: client.post(versions_path, json=same), range(2)))
    assert all(result.status_code == 201 and result.json()["version"] == 1 for result in reused)
    assert client.post(versions_path, json={**same, "user_id": "another_user"}).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda n: client.post(versions_path, json={"user_id": uid, "text": f"Version {n}"}), [2, 3]))
    assert all(result.status_code == 201 for result in results)
    assert {result.json()["version"] for result in results} == {2, 3}
    payload = {"user_id": uid, "card": verdict_card(idea, 3)}
    result = client.post("/verdicts", json=payload)
    assert result.status_code == 201, result.text
    assert client.post("/verdicts", json=payload).json() == result.json()
    assert client.get("/verdicts", params={"user_id": uid, "idea_id": idea}).json() == result.json()
    assert client.get(versions_path, params={"user_id": "another_user"}).status_code == 404
    assert client.get("/ideas", params={"user_id": uid}).json()["items"][0]["verdict"] == "GO"
    assert client.get("/ideas", params={"user_id": "another_user"}).json() == {"items": [], "next": None}
    assert [row["version"] for row in client.get(versions_path, params={"user_id": uid}).json()["versions"]] == [3, 2, 1]

    approval = {"run_id": "run_m2", "action": "deep search", "decision": "pending", "cost_usd": 0.03}
    assert client.put("/approvals", json=approval).json()["decision"] == "pending"
    assert client.put("/approvals", json={**approval, "decision": "approved"}).json()["decision"] == "approved"
    assert client.put("/approvals", json={**approval, "decision": "declined"}).status_code == 409
    assert client.get("/approvals", params={"run_id": "run_m2"}).json()["approvals"][0]["decision"] == "approved"
