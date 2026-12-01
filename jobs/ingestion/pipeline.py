"""Ingestion pipeline: raw records -> clean -> map -> dedupe -> link -> store (harness/10). Running it twice adds 0 cards.

Layers of duplicate protection, in order:
  1. exact:   `dedupe_key = sha256(canonical_url)`. Same key + same platform + same text -> dropped; same key on ANOTHER platform -> linked
              (one card, two `card_sources` rows: this is what makes "independent sources on >= 2 platforms" computable).
  2. near:    same SOURCE, same normalised name, Jaccard(5-gram character shingles) >= 0.9 -> dropped as a near duplicate.
  3. linking: DIFFERENT platform, same normalised name, Jaccard(one_liner tokens) >= 0.8 -> linked into the existing card.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from .mapping import name_norm, to_candidate

NEAR_DUP = 0.9
LINK = 0.8
SHINGLE = 5
MAX_MERGED_TEXT = 9000


def shingles(text: str, n: int = SHINGLE) -> set[str]:
    squashed = " ".join(text.lower().split())
    return {squashed[i : i + n] for i in range(max(1, len(squashed) - n + 1))}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def text_sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@dataclass
class Result:
    added: int = 0
    linked: int = 0
    updated: int = 0
    dropped: int = 0
    reasons: Counter[str] = field(default_factory=Counter)

    def summary(self) -> dict[str, Any]:
        return {"added": self.added, "linked": self.linked, "updated": self.updated, "dropped": self.dropped, "reasons": dict(self.reasons)}


class MemoryStore:
    """Card store keyed by dedupe key. The KB service exposes the same shape through `/ingest`; snapshots are this store serialised."""

    def __init__(self) -> None:
        self.cards: dict[str, dict[str, Any]] = {}
        self._by_name: dict[str, list[str]] = {}

    def __len__(self) -> int:
        return len(self.cards)

    def get(self, key: str) -> dict[str, Any] | None:
        return self.cards.get(key)

    def put(self, key: str, entry: dict[str, Any]) -> None:
        if key not in self.cards:
            self._by_name.setdefault(name_norm(entry["card"]["name"]), []).append(key)
        self.cards[key] = entry

    def same_name(self, name: str) -> list[dict[str, Any]]:
        return [self.cards[k] for k in self._by_name.get(name_norm(name), [])]


def _new_entry(candidate: dict[str, Any]) -> dict[str, Any]:
    source = dict(candidate["sources"][0], text_sha=text_sha(candidate["card"]["text"]))
    return {"dedupe_key": candidate["key"], "card": candidate["card"], "sources": [source]}


def _merge_source(entry: dict[str, Any], candidate: dict[str, Any]) -> str:
    """Attach a candidate's source row to an existing card. Returns 'dropped' (nothing changed), 'updated' or 'linked'."""
    new = dict(candidate["sources"][0], text_sha=text_sha(candidate["card"]["text"]))
    for row in entry["sources"]:
        if row["platform"] == new["platform"] and row["url"] == new["url"]:
            if row.get("text_sha") == new["text_sha"]:
                return "dropped"
            row.update(new)
            if row["platform"] == entry["card"]["source"]:  # the primary platform changed its text: refresh the card (and re-chunk)
                entry["card"]["text"] = candidate["card"]["text"]
                entry["card"]["fetched_at"] = candidate["card"]["fetched_at"]
            return "updated"
    entry["sources"].append(new)
    extra = candidate["card"]["text"]
    if extra and extra[:80] not in entry["card"]["text"] and len(entry["card"]["text"]) < MAX_MERGED_TEXT:
        entry["card"]["text"] = (entry["card"]["text"] + "\n\n" + extra)[:MAX_MERGED_TEXT]
    for tag in candidate["card"]["niche_tags"]:
        if tag not in entry["card"]["niche_tags"] and len(entry["card"]["niche_tags"]) < 3:
            entry["card"]["niche_tags"].append(tag)
    return "linked"


def ingest(records: Iterable[dict[str, Any]], store: MemoryStore) -> Result:
    result = Result()
    for raw in records:
        candidate, reason = to_candidate(raw)
        if candidate is None:
            result.dropped += 1
            result.reasons[reason or "invalid"] += 1
            continue
        key = candidate["key"]
        existing = store.get(key)
        if existing is not None:
            outcome = _merge_source(existing, candidate)
            setattr(result, outcome, getattr(result, outcome) + 1)
            if outcome == "dropped":
                result.reasons["unchanged"] += 1
            continue
        card = candidate["card"]
        shingled = shingles(card["text"])
        platform = card["source"]
        verdict: tuple[str, dict[str, Any]] | None = None
        for other in store.same_name(card["name"]):
            if other["card"]["source"] == platform and jaccard(shingled, shingles(other["card"]["text"])) >= NEAR_DUP:
                verdict = ("near_duplicate", other)
                break
            if (
                other["card"]["source"] != platform
                and jaccard(set(card["summary"].lower().split()), set(other["card"]["summary"].lower().split())) >= LINK
            ):
                verdict = ("link", other)
                break
        if verdict is None:
            store.put(key, _new_entry(candidate))
            result.added += 1
        elif verdict[0] == "near_duplicate":
            result.dropped += 1
            result.reasons["near_duplicate"] += 1
        else:
            outcome = _merge_source(verdict[1], candidate)
            setattr(result, outcome, getattr(result, outcome) + 1)
    return result
