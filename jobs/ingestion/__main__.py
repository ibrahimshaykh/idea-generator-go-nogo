"""`python -m jobs.ingestion --source hn|github|producthunt|reddit|snapshot [--limit N]` (harness/10).

  --source hn|github|devto   fetch fresh raw records (public APIs; in the cluster via M5), then ingest them into the snapshot store
  --source snapshot          rebuild everything from data/snapshot with NO network
  --out-dir DIR              where to write the resulting snapshot (default data/snapshot; use a temp dir for dry runs)
  --kb URL                   also POST the cards to the KB service /ingest (batches of 64); default is the KB_URL env var if set

The job exits non-zero when a source that should have data produced neither additions nor drops (the drift report surfaces it).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import sources
from .pipeline import MemoryStore, ingest
from .snapshot import SNAPSHOT_DIR, read_snapshot, write_snapshot

ALIASES = {"hn": "hackernews", "hackernews": "hackernews", "github": "github", "devto": "devto"}
BATCH = 64


def _raw_records(source: str) -> list[dict[str, Any]]:
    path = sources.RAW_DIR / f"{source}.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def push_to_kb(store: MemoryStore, kb_url: str) -> int:
    import urllib.request

    entries = sorted(store.cards.values(), key=lambda e: e["card"]["id"])
    pushed = 0
    for start in range(0, len(entries), BATCH):
        batch = [{**e["card"], "dedupe_key": e["dedupe_key"], "sources": e["sources"]} for e in entries[start : start + BATCH]]
        request = urllib.request.Request(
            f"{kb_url.rstrip('/')}/ingest", data=json.dumps({"cards": batch}).encode("utf-8"), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (in-cluster service URL from env)
            pushed += json.loads(response.read()).get("received", 0)
    return pushed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jobs.ingestion")
    parser.add_argument("--source", required=True, choices=[*ALIASES, "snapshot", "producthunt", "reddit"])
    parser.add_argument("--limit", type=int, default=900)
    parser.add_argument("--out-dir", type=Path, default=SNAPSHOT_DIR)
    parser.add_argument("--kb", default=os.environ.get("KB_URL", ""))
    parser.add_argument("--no-fetch", action="store_true", help="ingest the cached output/raw files without fetching")
    args = parser.parse_args(argv)

    if args.source in ("producthunt", "reddit"):
        print(f"{args.source}: needs credentials / approval that are not configured; use hn|github|devto|snapshot", file=sys.stderr)
        return 2
    if args.source == "snapshot":
        store = read_snapshot(args.out_dir)
        print(json.dumps({"source": "snapshot", "cards": len(store)}))
    else:
        source = ALIASES[args.source]
        store = read_snapshot(args.out_dir) if (args.out_dir / "cards.jsonl").exists() else MemoryStore()
        if not args.no_fetch:
            sources.collect(source, args.limit)
        result = ingest(_raw_records(source), store)
        print(json.dumps({"source": source, **result.summary(), "cards_total": len(store)}))
        if result.added + result.dropped + result.linked + result.updated == 0:
            print(f"{source}: produced nothing (added+dropped == 0): flagging as a failed run", file=sys.stderr)
            return 1
        write_snapshot(store, args.out_dir, created_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    if args.kb:
        print(json.dumps({"pushed_to_kb": push_to_kb(store, args.kb)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
