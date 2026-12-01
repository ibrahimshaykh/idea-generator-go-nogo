"""Committed snapshot (harness/10): `data/snapshot/cards.jsonl` + `MANIFEST.json`. Rebuilds the whole KB with NO network.

One card per line = the IdeaCard fields plus `dedupe_key` and `sources` (the `card_sources` rows). Lines are sorted by card id and keys are
sorted, so the file is byte-stable: a refresh produces a reviewable diff. No keys, user data or raw HTML ever enter it.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from .pipeline import MemoryStore

SNAPSHOT_DIR = Path("data/snapshot")
CARDS = "cards.jsonl"
MANIFEST = "MANIFEST.json"


def _line(entry: dict[str, Any]) -> str:
    return json.dumps({**entry["card"], "dedupe_key": entry["dedupe_key"], "sources": entry["sources"]}, ensure_ascii=False, sort_keys=True)


def write_snapshot(store: MemoryStore, directory: Path = SNAPSHOT_DIR, created_at: str = "") -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=True)
    entries = sorted(store.cards.values(), key=lambda e: e["card"]["id"])
    body = "".join(_line(e) + "\n" for e in entries)
    (directory / CARDS).write_text(body, encoding="utf-8", newline="\n")
    manifest = {
        "count": len(entries),
        "per_source": dict(sorted(Counter(e["card"]["source"] for e in entries).items())),
        "per_platform": dict(sorted(Counter(s["platform"] for e in entries for s in e["sources"]).items())),
        "multi_platform_cards": sum(1 for e in entries if len({s["platform"] for s in e["sources"]}) > 1),
        "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        "created_at": created_at,
        "tool_versions": {"python": f"{sys.version_info.major}.{sys.version_info.minor}", "pipeline": "ingestion@v1"},
    }
    (directory / MANIFEST).write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return manifest


def read_snapshot(directory: Path = SNAPSHOT_DIR) -> MemoryStore:
    store = MemoryStore()
    for line in (directory / CARDS).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        data = json.loads(line)
        key, sources = data.pop("dedupe_key"), data.pop("sources")
        store.put(key, {"dedupe_key": key, "card": data, "sources": sources})
    return store


def verify_manifest(directory: Path = SNAPSHOT_DIR) -> list[str]:
    """Problems between the manifest and the file (empty list = consistent)."""
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    body = (directory / CARDS).read_text(encoding="utf-8")
    problems = []
    if hashlib.sha256(body.encode("utf-8")).hexdigest() != manifest["sha256"]:
        problems.append("sha256 does not match cards.jsonl")
    if len([line for line in body.splitlines() if line.strip()]) != manifest["count"]:
        problems.append("count does not match cards.jsonl")
    return problems
