"""In-memory hybrid index: the retrieval core shared by the KB service (memory backend), the offline retrieval gate and the ablation.

Pipeline (harness/09): filters -> dense top 50 + sparse top 50 -> RRF top 30 -> rerank -> top k (one best chunk per card).
`mode` exists for the ablation study: vector | keyword | hybrid | hybrid+rerank (default).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from .chunking import chunk_card, split_sentences
from .embed import Embedder, HashingEmbedder, SparseVector, cosine, tokens
from .fusion import rrf
from .rerank import LexicalReranker, Reranker, normalise_name
from .sparse import BM25

TOP_DENSE = TOP_SPARSE = 50
TOP_FUSED = 30
RERANK_TOP = int(os.environ.get("RERANK_TOP", str(TOP_FUSED)))  # a slow cluster CPU can rerank only the head of the fused list
DEFAULT_K, MAX_K = 8, 20
QUOTE_MAX = 280
STALE_DAYS = 7
MIN_CARDS_PER_NICHE = 15
MODES = ("vector", "keyword", "hybrid", "hybrid+rerank")


def utcnow() -> datetime:
    return datetime.now(UTC)


def _day(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def best_quote(text: str, query: str) -> str:
    """A verbatim substring of `text` (<= 280 chars): the sentence with most query terms plus following sentences while they fit."""
    sentences = split_sentences(text)
    if not sentences:
        return text[:QUOTE_MAX]
    wanted = set(tokens(query))
    scored = [(len(wanted & set(tokens(s))), -i, i) for i, s in enumerate(sentences)]
    start = max(scored)[2]
    quote = sentences[start]
    for follower in sentences[start + 1 :]:
        if len(quote) + 1 + len(follower) > QUOTE_MAX:
            break
        quote = f"{quote} {follower}"
    if len(quote) > QUOTE_MAX:
        quote = quote[:QUOTE_MAX].rsplit(" ", 1)[0] or quote[:QUOTE_MAX]
    return quote


class MemoryIndex:
    backend = "memory"

    def __init__(self, embedder: Embedder | None = None, reranker: Reranker | None = None, clock: Callable[[], datetime] = utcnow) -> None:
        self.embedder: Embedder = embedder or HashingEmbedder()
        self.reranker: Reranker = reranker or LexicalReranker()
        self.clock = clock
        self.cards: dict[str, dict[str, Any]] = {}
        self.chunks: dict[str, dict[str, Any]] = {}
        self.vectors: dict[str, SparseVector] = {}
        self.bm25 = BM25()
        self.runs: dict[str, dict[str, Any]] = {}
        self.version = 0  # kb_index_version: bumped on every change; part of the retrieval cache key

    # ------------------------------------------------------------------ writes
    def add_card(self, card: dict[str, Any]) -> int:
        """Insert or replace one card and (re)build its chunks. Returns the number of chunks. Idempotent by card id and chunk id."""
        card_id = card["id"]
        for chunk_id in [c for c in self.chunks if c.startswith(f"{card_id}#c")]:
            self.bm25.remove(chunk_id)
            del self.chunks[chunk_id], self.vectors[chunk_id]
        self.cards[card_id] = card
        chunks = chunk_card(card)
        for chunk in chunks:
            assert chunk["chunk_id"].split("#")[0] == card_id  # a chunk can never lose its card id
            self.chunks[chunk["chunk_id"]] = chunk
            self.vectors[chunk["chunk_id"]] = self.embedder.embed(chunk["text"])
            self.bm25.add(chunk["chunk_id"], chunk["text"])
        self.version += 1
        return len(chunks)

    def add_cards(self, cards: list[dict[str, Any]]) -> int:
        return sum(self.add_card(card) for card in cards)

    # ------------------------------------------------------------------ filters
    @staticmethod
    def _platforms(card: dict[str, Any]) -> set[str]:
        return {s["platform"] for s in card.get("sources", [])} | {card["source"]}

    def allowed_cards(
        self, date_from: Any = None, date_to: Any = None, source: list[str] | None = None, niche: list[str] | None = None
    ) -> set[str] | None:
        if not (date_from or date_to or source or niche):
            return None
        lo, hi = _day(date_from), _day(date_to)
        out: set[str] = set()
        for card_id, card in self.cards.items():
            when = _day(card.get("published_at")) or _day(card.get("fetched_at"))  # falls back to fetched_at
            if lo and (when is None or when < lo):
                continue
            if hi and (when is None or when > hi):
                continue
            if source and not (self._platforms(card) & set(source)):
                continue
            if niche and not (set(card.get("niche_tags", [])) & set(niche)):
                continue
            out.add(card_id)
        return out

    # ------------------------------------------------------------------ storage hooks (a Postgres/Qdrant backend overrides these)
    def _chunk_ids_of(self, allowed_cards: set[str] | None) -> set[str] | None:
        return None if allowed_cards is None else {cid for cid, c in self.chunks.items() if c["card_id"] in allowed_cards}

    def _dense_ranked(self, query: str, allowed_cards: set[str] | None) -> list[str]:
        """Chunk ids by cosine similarity, best first (top 50, positive scores only)."""
        allowed = self._chunk_ids_of(allowed_cards)
        query_vector = self.embedder.embed(query)
        pool = self.vectors if allowed is None else {cid: self.vectors[cid] for cid in allowed}
        ranked = sorted(((cosine(query_vector, v), cid) for cid, v in pool.items()), key=lambda t: (-t[0], t[1]))
        return [cid for score, cid in ranked[:TOP_DENSE] if score > 0]

    def _sparse_ranked(self, query: str, allowed_cards: set[str] | None) -> list[str]:
        """Chunk ids by keyword relevance, best first (top 50)."""
        return [cid for cid, _ in self.bm25.search(query, self._chunk_ids_of(allowed_cards), TOP_SPARSE)]

    def _chunks_for(self, chunk_ids: list[str]) -> dict[str, dict[str, Any]]:
        return {cid: self.chunks[cid] for cid in chunk_ids}

    def chunk_count(self) -> int:
        return len(self.chunks)

    # ------------------------------------------------------------------ search
    def search(
        self,
        query: str,
        k: int = DEFAULT_K,
        date_from: Any = None,
        date_to: Any = None,
        source: list[str] | None = None,
        niche: list[str] | None = None,
        mode: str = "hybrid+rerank",
    ) -> dict[str, Any]:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        k = max(1, min(int(k), MAX_K))
        allowed_cards = self.allowed_cards(date_from, date_to, source, niche)
        dense = self._dense_ranked(query, allowed_cards) if mode in ("vector", "hybrid", "hybrid+rerank") else []
        sparse = self._sparse_ranked(query, allowed_cards) if mode in ("keyword", "hybrid", "hybrid+rerank") else []

        if mode == "vector":
            ordered = [(cid, 0.0) for cid in dense]
        elif mode == "keyword":
            ordered = [(cid, 0.0) for cid in sparse]
        else:
            ordered = rrf([dense, sparse], top=TOP_FUSED)

        chunks = self._chunks_for([cid for cid, _ in ordered])
        if mode == "hybrid+rerank" and ordered:
            ordered = ordered[: max(RERANK_TOP, k)]
            candidates = [{**chunks[cid], "card_name": self.cards[chunks[cid]["card_id"]]["name"]} for cid, _ in ordered]
            scores = self.reranker.score(query, candidates)
            ordered = sorted(((cid, s) for (cid, _), s in zip(ordered, scores)), key=lambda t: (-t[1], t[0]))
        elif mode != "hybrid":  # single-list modes carry no fusion score: report the reciprocal rank
            ordered = [(cid, 1.0 / (i + 1)) for i, (cid, _) in enumerate(ordered)]

        items, seen = [], set()
        now = self.clock()
        for chunk_id, score in ordered:
            chunk = chunks[chunk_id]
            if chunk["card_id"] in seen:
                continue  # one best chunk per card keeps the evidence independent
            seen.add(chunk["card_id"])
            card = self.cards[chunk["card_id"]]
            items.append(
                {
                    "evidence_id": chunk_id,
                    "card_id": card["id"],
                    "quote": best_quote(chunk["text"], query),
                    "source": card["source"],
                    "url": card["url"],
                    "retrieved_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "card_name": card["name"],
                    "niche": (card.get("niche_tags") or ["general"])[0],
                    "score": round(float(score), 6),
                    "published_at": card.get("published_at"),
                }
            )
            if len(items) >= k:
                break
        return {
            "query": query,
            "items": items,
            "freshness": self._freshness(allowed_cards),
            "coverage": self._coverage(allowed_cards),
            "kb_index_version": self.version,
        }

    # ------------------------------------------------------------------ freshness, coverage, lookups
    def _slice(self, allowed: set[str] | None) -> list[dict[str, Any]]:
        return list(self.cards.values()) if allowed is None else [self.cards[c] for c in sorted(allowed)]

    def _freshness(self, allowed: set[str] | None) -> dict[str, Any]:
        fetched = sorted(d for d in (_day(c.get("fetched_at")) for c in self._slice(allowed)) if d)
        newest = fetched[-1] if fetched else None
        stale = newest is None or (self.clock().date() - newest) > timedelta(days=STALE_DAYS)
        return {"newest": newest.isoformat() if newest else None, "oldest": fetched[0].isoformat() if fetched else None, "stale": stale}

    def _coverage(self, allowed: set[str] | None) -> dict[str, Any]:
        cards = self._slice(allowed)
        per_source: dict[str, int] = {}
        for card in cards:
            for platform in sorted(self._platforms(card)):
                per_source[platform] = per_source.get(platform, 0) + 1
        return {"niche_cards": len(cards), "sources": dict(sorted(per_source.items())), "n_platforms": len(per_source)}

    def record_run(self, run: dict[str, Any]) -> None:
        """One ingestion run (harness/10 step 5). Idempotent by run id."""
        self.runs.setdefault(run["run_id"], run)

    def stats(self) -> dict[str, Any]:
        today = self.clock().date()
        per_source: dict[str, dict[str, Any]] = {}
        per_niche: dict[str, dict[str, Any]] = {}
        for card in self.cards.values():
            s = per_source.setdefault(card["source"], {"n": 0, "newest_fetched_at": None})
            s["n"] += 1
            fetched = _day(card.get("fetched_at"))
            if fetched and (s["newest_fetched_at"] is None or fetched.isoformat() > s["newest_fetched_at"]):
                s["newest_fetched_at"] = fetched.isoformat()
            n = per_niche.setdefault((card.get("niche_tags") or ["general"])[0], {"n": 0, "newest_published_at": None})
            n["n"] += 1
            published = _day(card.get("published_at"))
            if published and (n["newest_published_at"] is None or published.isoformat() > n["newest_published_at"]):
                n["newest_published_at"] = published.isoformat()
        stale = sorted(
            name
            for name, s in per_source.items()
            if not s["newest_fetched_at"] or (today - date.fromisoformat(s["newest_fetched_at"])).days > STALE_DAYS
        )
        return {
            "cards": len(self.cards),
            "chunks": self.chunk_count(),
            "per_source": dict(sorted(per_source.items())),
            "per_niche": dict(sorted(per_niche.items())),
            "stale_sources": stale,
            "niches_below_min": sorted(name for name, n in per_niche.items() if n["n"] < MIN_CARDS_PER_NICHE),
            "kb_index_version": self.version,
        }

    def get_card(self, card_id: str) -> dict[str, Any] | None:
        return self.cards.get(card_id)

    def find_by_name(self, name: str) -> list[dict[str, Any]]:
        wanted = normalise_name(name)
        return [c for c in self.cards.values() if normalise_name(c["name"]) == wanted] if wanted else []

    def check_competitors(self, names: list[str]) -> dict[str, Any]:
        """Competitor existence rule (Guide 12 #4): a named competitor must exist as a KB card."""
        found, missing = {}, []
        for name in names:
            hits = self.find_by_name(name)
            if hits:
                found[name] = hits[0]["id"]
            else:
                missing.append(name)
        return {"found": found, "missing": missing}
