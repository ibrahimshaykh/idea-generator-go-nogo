"""Daily CronJob: staged records are ingested idempotently, freshness is checked, the drift hook is notified, exit codes tell the story."""

import json
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from jobs.ingestion import daily
from jobs.ingestion.pipeline import MemoryStore, ingest
from jobs.ingestion.snapshot import write_snapshot


def record(n: int) -> dict[str, Any]:
    return {
        "id": f"hn-{n}",
        "platform": "hackernews",
        "page_url": f"https://news.ycombinator.com/item?id={n}",
        "product_url": f"https://tool{n}.example.com/",
        "title": f"Show HN: Tool{n} - reminders for freelancers",
        "body": f"Freelancers struggle to chase late payments, so tool {n} sends polite reminders automatically.",
        "published_at": "2026-11-01",
        "fetched_at": "2026-12-01T00:00:00Z",
        "signals": {},
    }


@pytest.fixture()
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    snapshot, staged = tmp_path / "snapshot", tmp_path / "staged"
    staged.mkdir()
    store = MemoryStore()
    ingest([record(i) for i in range(5)], store)
    write_snapshot(store, snapshot, created_at="2026-12-01T00:00:00Z")
    pushed: list[int] = []
    monkeypatch.setattr(daily, "push_to_kb", lambda s, url: pushed.append(len(s)) or len(s))
    calls: list[tuple[str, dict | None]] = []
    state = {"stale": []}

    def http(url: str, body: dict | None = None) -> dict:
        calls.append((url, body))
        return {"stale_sources": state["stale"], "kb_index_version": 7, "cards": 5}

    return {"snapshot": snapshot, "staged": staged, "pushed": pushed, "calls": calls, "state": state, "http": http}


def go(world: dict[str, Any], drift: str = "http://agentops:8007") -> int:
    return daily.run("http://kb:8020", world["staged"], world["snapshot"], drift, world["http"])


def test_a_quiet_day_adds_nothing_and_exits_ok(world: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    assert go(world) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["cards_before"] == out["cards_after"] == 5 and world["pushed"] == [5] and out["drift_report"] == "sent"


def test_staged_records_are_ingested_and_a_rerun_adds_zero(world: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    (world["staged"] / "hackernews.jsonl").write_text("\n".join(json.dumps(record(i)) for i in range(3, 9)) + "\n", encoding="utf-8")
    assert go(world) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["cards_after"] == 9 and first["hackernews"]["added"] == 4  # records 3 and 4 were already in the snapshot
    assert go(world) == 0
    assert (
        json.loads(capsys.readouterr().out)["cards_after"] == 9
    )  # the snapshot is read-only here, so a rerun starts from 5 again and reaches the same 9


def test_freshness_report_goes_to_the_drift_hook(world: dict[str, Any]) -> None:
    go(world)
    urls = [u for u, _ in world["calls"]]
    assert urls == ["http://kb:8020/runs"] * 3 + ["http://kb:8020/stats", "http://agentops:8007/drift"]  # one run row per source
    assert world["calls"][-1][1]["kind"] == "kb_freshness" and world["calls"][-1][1]["report"]["kb_index_version"] == 7


def test_a_stale_source_makes_the_job_exit_2(world: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    world["state"]["stale"] = ["devto"]
    assert go(world) == 2
    assert json.loads(capsys.readouterr().out)["stale_sources"] == ["devto"]


def test_a_missing_drift_hook_never_fails_the_ingestion(world: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    def http(url: str, body: dict | None = None) -> dict:
        if url.endswith("/drift"):
            raise urllib.error.URLError("agentops not deployed")
        return {"stale_sources": [], "kb_index_version": 1}

    assert daily.run("http://kb:8020", world["staged"], world["snapshot"], "http://agentops:8007", http) == 0
    assert "not sent" in json.loads(capsys.readouterr().out)["drift_report"]
    assert daily.run("http://kb:8020", world["staged"], world["snapshot"], "", http) == 0  # no hook configured: simply skipped


def test_a_kb_that_rejects_the_push_fails_the_job(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(store: MemoryStore, url: str) -> int:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(daily, "push_to_kb", refuse)
    assert go(world) == 1
