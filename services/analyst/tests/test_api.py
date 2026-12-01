"""M7 HTTP contract: probes, niches, gaps, features, recompute, failure reporting; and the stemmer copy stays identical to the KB's."""

import time
from pathlib import Path
from typing import Any

import pytest
from a_helpers import TODAY, corpus
from fastapi.testclient import TestClient
from m7.main import create_app

ROOT = Path(__file__).resolve().parents[3]


class FakeSource:
    def __init__(self, cards: list[dict[str, Any]] | None = None, fail: bool = False) -> None:
        self.cards = corpus() if cards is None else cards
        self.fail = fail
        self.saved: list[dict[str, Any]] = []

    def load_cards(self) -> list[dict[str, Any]]:
        if self.fail:
            raise RuntimeError("database unavailable")
        return self.cards

    def save(self, result: dict[str, Any]) -> None:
        self.saved.append(result)


def make_client(source: FakeSource) -> TestClient:
    return TestClient(create_app(source, today=lambda: TODAY, autostart=False))


def wait_ready(client: TestClient, timeout: float = 30.0) -> int:
    deadline = time.time() + timeout
    while time.time() < deadline:
        code = client.get("/ready").status_code
        body = client.get("/ready").json()
        if code == 200 or (body["error"] and not body["computing"]):
            return code
        time.sleep(0.1)
    raise AssertionError("niches were not computed in time")


@pytest.fixture(scope="module")
def ready_client() -> TestClient:
    source = FakeSource()
    client = make_client(source)
    assert client.post("/recompute").status_code == 202
    assert wait_ready(client) == 200
    client.source = source  # type: ignore[attr-defined]
    return client


def test_not_ready_before_the_first_computation() -> None:
    client = make_client(FakeSource())
    assert client.get("/health").json() == {"status": "ok", "service": "analyst"}
    ready = client.get("/ready")
    assert ready.status_code == 503 and ready.json()["ready"] is False
    assert client.get("/niches").status_code == 503 and client.get("/niches").json()["error"]["code"] == "NOT_READY"


def test_recompute_writes_the_result_to_the_store(ready_client: TestClient) -> None:
    saved = ready_client.source.saved  # type: ignore[attr-defined]
    assert len(saved) == 1 and len(saved[0]["niches"]) == 3 and len(saved[0]["misc"]) == 5
    body = ready_client.get("/ready").json()
    assert body == {"ready": True, "computing": False, "empty": False, "error": ""}


def test_niches_listing_and_status_filter(ready_client: TestClient) -> None:
    body = ready_client.get("/niches").json()
    assert len(body["niches"]) == 3 and body["n_misc"] == 5 and body["computed_for"] == "2026-12-15"
    assert all({"id", "name", "size", "status", "trend_slope", "features"} <= set(n) for n in body["niches"])
    assert "series" not in body["niches"][0]
    statuses = {n["status"] for n in body["niches"]}
    for status in statuses:
        assert all(n["status"] == status for n in ready_client.get("/niches", params={"status": status}).json()["niches"])
    assert ready_client.get("/niches", params={"status": "booming"}).status_code == 422


def test_niche_detail_has_the_series_and_top_cards(ready_client: TestClient) -> None:
    niche_id = ready_client.get("/niches").json()["niches"][0]["id"]
    detail = ready_client.get(f"/niches/{niche_id}").json()
    assert len(detail["series"]) == 24 and 0 < len(detail["top_cards"]) <= 10 and detail["terms"]
    missing = ready_client.get("/niches/no-such-niche")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_FOUND"


def test_gaps_are_evidence_backed_and_filterable(ready_client: TestClient) -> None:
    everything = ready_client.get("/gaps").json()
    assert everything["total"] >= 3 and all(len(g["evidence_ids"]) >= 3 for g in everything["gaps"])
    niche = everything["gaps"][0]["niche"]
    only = ready_client.get("/gaps", params={"niche": niche, "limit": 1}).json()
    assert len(only["gaps"]) == 1 and only["gaps"][0]["niche"] == niche and only["total"] >= 1
    assert ready_client.get("/gaps", params={"limit": 0}).status_code == 422


def test_features_for_m9(ready_client: TestClient) -> None:
    niche_id = ready_client.get("/niches").json()["niches"][0]["id"]
    features = ready_client.get("/features", params={"niche": niche_id}).json()
    assert {"n_competitors_in_niche", "saturation", "trend_growth", "funding_median_usd", "status"} <= set(features)
    assert ready_client.get("/features", params={"niche": "nope"}).status_code == 404


def test_recompute_is_idempotent_and_deterministic(ready_client: TestClient) -> None:
    before = ready_client.get("/niches").json()
    assert ready_client.post("/recompute").status_code == 202
    time.sleep(0.2)
    assert wait_ready(ready_client) == 200
    after = ready_client.get("/niches").json()
    assert [(n["id"], n["name"], n["size"]) for n in before["niches"]] == [(n["id"], n["name"], n["size"]) for n in after["niches"]]
    assert len(ready_client.get("/gaps").json()["gaps"]) == len(ready_client.get("/gaps").json()["gaps"])


def test_a_failing_store_is_reported_through_ready_not_swallowed() -> None:
    client = make_client(FakeSource(fail=True))
    client.post("/recompute")
    assert wait_ready(client) == 503
    body = client.get("/ready").json()
    assert body["ready"] is False and "database unavailable" in body["error"]


def test_an_empty_kb_is_ready_but_flagged_empty() -> None:
    client = make_client(FakeSource(cards=[]))
    client.post("/recompute")
    assert wait_ready(client) == 200
    assert client.get("/ready").json()["empty"] is True and client.get("/niches").json()["niches"] == []


def test_the_stemmer_copy_is_identical_to_the_kbs() -> None:
    """Separate images cannot import each other, so the copy must not drift: everything after the module docstring is the same."""
    marker = "from __future__ import annotations"
    mine = (ROOT / "services/analyst/src/stem.py").read_text(encoding="utf-8")
    theirs = (ROOT / "services/kb/src/stem.py").read_text(encoding="utf-8")
    assert mine.split(marker, 1)[1] == theirs.split(marker, 1)[1]
