"""M6 HTTP contract (harness/04): /search, /ingest (idempotent), /stats, /cards, /competitors/check, probes, error envelope."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from kb_helpers import NOW
from m6.index import MemoryIndex
from m6.main import create_app

from schemas.models import EvidenceItem

EVIDENCE_FIELDS = {"evidence_id", "card_id", "quote", "source", "url", "retrieved_at"}


@pytest.fixture()
def client(index: MemoryIndex) -> TestClient:
    return TestClient(create_app(index))


def idea_card(n: int, name: str = "Newtool", text: str = "A brand new tool for planning sprints with a small team.") -> dict[str, Any]:
    return {
        "id": f"card_{n:04x}",
        "name": name,
        "summary": "Sprint planning for small teams",
        "problem": "",
        "customer": "small teams",
        "niche_tags": ["productivity"],
        "stage": "launched",
        "funding_usd": None,
        "source": "hackernews",
        "url": f"https://newtool{n}.example.com",
        "published_at": "2026-11-01",
        "fetched_at": "2026-12-01",
        "text": text,
    }


def test_probes(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok", "service": "kb"}
    ready = client.get("/ready").json()
    assert ready["ready"] is True and ready["cards"] == 6 and ready["empty"] is False and ready["backend"] == "memory"
    assert TestClient(create_app(MemoryIndex(clock=lambda: NOW))).get("/ready").json()["empty"] is True  # explicitly empty, still ready


def test_search_returns_citable_evidence_items(client: TestClient) -> None:
    body = client.post("/search", json={"query": "invoice reminders for freelancers", "run_id": "r1"}).json()
    assert body["items"] and body["items"][0]["card_name"] == "Remindly"
    for item in body["items"]:
        assert EVIDENCE_FIELDS <= set(item) and {"card_name", "niche", "score", "published_at"} <= set(item)
        EvidenceItem.model_validate({k: item[k] for k in EVIDENCE_FIELDS})  # chunk id embeds the card id, quote/url valid
    assert {"newest", "oldest"} <= set(body["freshness"]) and "niche_cards" in body["coverage"]


def test_search_filters_and_k(client: TestClient) -> None:
    body = {"query": "budget tracker reminders", "filters": {"niche": ["fintech"], "source": ["github"], "date_to": "2025-01-01"}, "k": 3}
    assert [i["card_id"] for i in client.post("/search", json=body).json()["items"]] == ["card_0005"]
    many = client.post("/search", json={"query": "tool tracker dashboard notes", "k": 1}).json()["items"]
    assert len(many) == 1


@pytest.mark.parametrize("bad", [{"query": ""}, {"query": "x", "k": 0}, {"query": "x", "k": 21}, {"query": "x", "extra": 1}, {}])
def test_invalid_search_uses_the_error_envelope(client: TestClient, bad: dict[str, Any]) -> None:
    r = client.post("/search", json=bad)
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_ingest_is_idempotent(client: TestClient) -> None:
    cards = [idea_card(100 + i, f"Tool{i}") for i in range(5)]
    first = client.post("/ingest", json={"cards": cards, "source": "hackernews", "run_id": "r1"}).json()
    assert first["added"] == 5 and first["duplicates"] == 0 and first["cards"] == 11
    version = first["kb_index_version"]
    second = client.post("/ingest", json={"cards": cards, "source": "hackernews", "run_id": "r2"}).json()
    assert second["added"] == 0 and second["duplicates"] == 5 and second["cards"] == 11
    assert second["kb_index_version"] == version  # nothing changed, so the retrieval cache is not invalidated
    assert client.get("/cards/card_0064").json()["sources"][0]["platform"] == "hackernews"


def test_ingest_changed_card_updates_and_bumps_the_index_version(client: TestClient) -> None:
    client.post("/ingest", json={"cards": [idea_card(200)]})
    changed = client.post(
        "/ingest", json={"cards": [idea_card(200, text="Completely rewritten description of the sprint planning tool.")]}
    ).json()
    assert changed["added"] == 0 and changed["updated"] == 1 and changed["cards"] == 7
    hit = client.post("/search", json={"query": "rewritten description sprint planning"}).json()["items"][0]
    assert hit["card_id"] == "card_00c8"


def test_ingest_accepts_ingestion_extras_but_rejects_unknown_fields(client: TestClient) -> None:
    ok = {
        **idea_card(300),
        "dedupe_key": "abc",
        "sources": [{"platform": "github", "url": "https://github.com/a/b", "fetched_at": "2026-12-01"}],
    }
    assert client.post("/ingest", json={"cards": [ok]}).json()["added"] == 1
    assert client.post("/ingest", json={"cards": [{**idea_card(301), "rogue": 1}]}).status_code == 422
    assert client.post("/ingest", json={"cards": [{**idea_card(302), "id": "not-a-card-id"}]}).status_code == 422


def test_card_lookup_and_404_envelope(client: TestClient) -> None:
    assert client.get("/cards/card_0001").json()["name"] == "Remindly"
    missing = client.get("/cards/card_ffff")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_FOUND"
    assert client.get("/cards", params={"name": "kubeview"}).json()["cards"][0]["id"] == "card_0002"


def test_competitor_check_endpoint(client: TestClient) -> None:
    out = client.post("/competitors/check", json={"names": ["Remindly", "Ghostapp"]}).json()
    assert out == {"found": {"Remindly": "card_0001"}, "missing": ["Ghostapp"]}
    assert client.post("/competitors/check", json={"names": []}).status_code == 422


def test_stats_endpoint(client: TestClient) -> None:
    stats = client.get("/stats").json()
    assert stats["cards"] == 6 and stats["chunks"] >= 12 and "stale_sources" in stats and "niches_below_min" in stats


def test_niche_tags_are_derived_data_not_card_content(client: TestClient) -> None:
    """M7 rewrites niche tags; a re-ingested snapshot carrying the old taxonomy tags must count as unchanged, not as an update."""
    first = {**idea_card(400), "niche_tags": ["productivity"]}
    client.post("/ingest", json={"cards": [first]})
    again = {**first, "niche_tags": ["fintech", "education"]}
    out = client.post("/ingest", json={"cards": [again]}).json()
    assert out["added"] == 0 and out["updated"] == 0 and out["duplicates"] == 1
