"""Daily CronJob entry point (harness/10): ingest -> freshness check -> drift report hook. `python -m jobs.ingestion.daily`.

In the cluster only M5 reaches the internet, so this job never fetches: it ingests whatever the scouts staged under STAGED_DIR
(one `<source>.jsonl` of raw records per source, the same shape the fetchers write) on top of the committed snapshot, and pushes
the result to the KB, which ignores everything it already has (idempotent: a quiet day adds 0). Afterwards it reads the KB's
freshness report and posts it to the drift hook so a silently dead source shows up. Exit codes: 0 ok, 1 the KB rejected the push,
2 a source is stale (> 7 days since its newest fetch), so the Job is visibly red."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .__main__ import ALIASES, push_to_kb
from .pipeline import MemoryStore, ingest
from .snapshot import SNAPSHOT_DIR, read_snapshot

Http = Callable[[str, dict[str, Any] | None], dict[str, Any]]


def http_json(url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (in-cluster service URL from env)
        return json.loads(response.read())  # type: ignore[no-any-return]


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def staged_records(directory: Path, source: str) -> list[dict[str, Any]]:
    path = directory / f"{source}.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(kb_url: str, staged_dir: Path, snapshot_dir: Path, drift_url: str = "", http: Http = http_json) -> int:
    store: MemoryStore = read_snapshot(snapshot_dir)
    summary: dict[str, Any] = {"cards_before": len(store)}
    runs = []
    for source in sorted(set(ALIASES.values())):
        started = _now()
        result = ingest(staged_records(staged_dir, source), store)
        summary[source] = result.summary()
        runs.append(
            {
                "run_id": f"{source}-{started}",
                "source": source,
                "added": result.added,
                "dropped": result.dropped,
                "started_at": started,
                "finished_at": _now(),
            }
        )
    summary["cards_after"] = len(store)
    try:
        summary["pushed"] = push_to_kb(store, kb_url)
    except (urllib.error.URLError, OSError) as exc:
        print(json.dumps({**summary, "error": f"kb push failed: {exc}"}), file=sys.stderr)
        return 1

    for record in runs:
        try:
            http(f"{kb_url.rstrip('/')}/runs", record)
        except (urllib.error.URLError, OSError) as exc:
            summary["runs_not_recorded"] = str(exc)  # bookkeeping never fails an ingestion that already succeeded
    stats = http(f"{kb_url.rstrip('/')}/stats", None)
    summary["stale_sources"] = stats.get("stale_sources", [])
    summary["kb_index_version"] = stats.get("kb_index_version")
    if drift_url:
        try:
            http(f"{drift_url.rstrip('/')}/drift", {"kind": "kb_freshness", "report": stats})
            summary["drift_report"] = "sent"
        except (urllib.error.URLError, OSError) as exc:
            summary["drift_report"] = f"not sent: {exc}"  # M13 may not be deployed yet: never fail the ingestion for it
    print(json.dumps(summary, sort_keys=True))
    return 2 if summary["stale_sources"] else 0


def main() -> int:
    return run(
        os.environ["KB_URL"],
        Path(os.environ.get("STAGED_DIR", "/data/staged")),
        Path(os.environ.get("SNAPSHOT_DIR", str(SNAPSHOT_DIR))),
        os.environ.get("AGENTOPS_URL", ""),
    )


if __name__ == "__main__":
    sys.exit(main())
