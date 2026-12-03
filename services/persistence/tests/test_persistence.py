import ast
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from services.persistence.src.main import create_app
from services.persistence.src.services.cache_keys import verdict_key
from services.persistence.src.services.persistence import Persistence


def test_verdict_key_includes_profile_and_rubrics():
    common = {"user_id": "user_1", "idea_id": "idea_1", "version": 2, "weights_version": "w1", "engine": "m11@v1"}
    key = verdict_key(**common, profile_version=1, rubric_set="r1")
    assert key == "v1:verdict:user_1:idea_1:2:p1:rr1:ww1:em11@v1"
    assert key != verdict_key(**common, profile_version=2, rubric_set="r1")
    assert key != verdict_key(**common, profile_version=1, rubric_set="r2")
    with pytest.raises(TypeError):
        verdict_key(**common)
    with pytest.raises(ValueError):
        verdict_key(**common, profile_version=1, rubric_set="")


def test_routes_do_not_import_storage():
    routes = Path(__file__).resolve().parents[1] / "src" / "routes"
    assert list(routes.glob("*.py"))
    for path in routes.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                assert not {"repositories", "redis", "sqlalchemy"}.intersection((node.module or "").split("."))
            if isinstance(node, ast.Import):
                assert all(name.name.split(".")[0] not in {"repositories", "redis", "sqlalchemy"} for name in node.names)


class Cache:
    def __init__(self):
        self.entries = {}

    def get(self, key):
        return self.entries.get(key, (None, 0))[0]

    def put(self, key, value, ttl_s):
        self.entries[key] = (value, ttl_s)

    def delete_prefix(self, prefix):
        keys = [key for key in self.entries if key.startswith(prefix)]
        for key in keys:
            del self.entries[key]
        return len(keys)

    def ping(self):
        return True


class Database:
    def ping(self):
        return False


def test_cache_hit_miss_ttl_and_namespace():
    store = Cache()
    key = verdict_key("user_1", "idea_1", 2, 1, "r1", "w1", "m11@v1")
    other = verdict_key("user_11", "idea_1", 2, 1, "r1", "w1", "m11@v1")
    with TestClient(create_app(Persistence(Database(), store))) as client:
        miss = client.get(f"/cache/{key}")
        assert miss.status_code == 404 and miss.headers["X-Cache"] == "MISS"
        assert client.put(f"/cache/{key}", json={"value": None, "ttl_s": 42}).status_code == 204
        hit = client.get(f"/cache/{key}")
        assert hit.status_code == 200 and hit.headers["X-Cache"] == "HIT"
        assert hit.json() == {"value": None}
        assert store.entries[key] == (json.dumps(None), 42)
        assert client.put(f"/cache/{other}", json={"value": {}, "ttl_s": 42}).status_code == 204
        assert client.delete("/cache", params={"prefix": "v1:verdict:user_1:"}).json() == {"deleted": 1}
        assert client.get(f"/cache/{other}").headers["X-Cache"] == "HIT"
        assert client.delete("/cache", params={"prefix": "v1:verdict:*:"}).status_code == 422
        assert client.put("/cache/v1:verdict:unversioned", json={"value": {}, "ttl_s": 42}).status_code == 422
        assert 'cache_hits_total{kind="verdict"} 2' in client.get("/metrics").text


def test_dependency_failure_keeps_liveness_green():
    with TestClient(create_app(Persistence(Database(), Cache()))) as client:
        assert client.get("/health").json() == {"status": "ok", "service": "persistence"}
        readiness = client.get("/ready")
        assert readiness.status_code == 503
        assert readiness.json()["error"]["details"] == {"failing": ["postgres"]}
