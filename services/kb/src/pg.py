"""Postgres + Qdrant backend (harness/09 Storage).

Postgres is authoritative (cards, card_sources, chunks with a generated `tsv`, kb_meta). The Qdrant collection `chunks` (cosine, 384-d)
holds the vectors: point id = UUIDv5(chunk_id), payload {chunk_id, card_id, source, niche, published_at, fetched_at}. The retrieval pipeline
(filters -> dense + sparse -> RRF -> rerank -> top k) is inherited from MemoryIndex; only the storage hooks are overridden here. Card
METADATA is cached in memory (a few KB per card) so filters and /stats need no join; chunk text and vectors are never held in memory.

Deviation from the spec text: the sparse query is `to_tsquery('english', 't1 | t2 | ...')` (OR of cleaned tokens, ranked by ts_rank_cd)
rather than `websearch_to_tsquery`, whose implicit AND returns nothing for long natural-language queries. BM25 in memory is also OR.
"""

from __future__ import annotations

import hashlib
import threading
import uuid
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Any

import httpx
import psycopg2
import psycopg2.extras

from .chunking import chunk_card
from .embed import DIM, Embedder, raw_words, to_dense
from .index import TOP_DENSE, TOP_SPARSE, MemoryIndex, utcnow
from .rerank import Reranker

COLLECTION = "chunks"
NAMESPACE = uuid.UUID("6f1c0a5e-3d2b-4e8a-9c1d-5b7a2f0e4c11")
UPSERT_BATCH = 256
MAX_QUERY_TERMS = 8
MAX_CANDIDATES = 700  # bound on the chunks `ts_rank_cd` has to rank per query (about 1 ms each on the small cluster)


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(NAMESPACE, chunk_id))


class PgIndex(MemoryIndex):
    backend = "pg"

    def __init__(
        self,
        dsn: str,
        qdrant_url: str,
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        super().__init__(embedder, reranker, clock)
        self._lock = threading.RLock()
        self._df: dict[str, int] | None = None
        self._pg = psycopg2.connect(dsn)
        self._pg.autocommit = True
        self._qdrant = httpx.Client(base_url=qdrant_url.rstrip("/"), timeout=60)
        self._ensure_collection()
        self.load_cards()

    # ------------------------------------------------------------------ plumbing
    def _query(self, sql: str, params: tuple[Any, ...] | None = None) -> list[tuple[Any, ...]]:
        with self._lock, self._pg.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.description else []

    def _ensure_collection(self) -> None:
        if self._qdrant.get(f"/collections/{COLLECTION}").status_code == 200:
            return
        body = {"vectors": {"size": DIM, "distance": "Cosine"}}
        self._qdrant.put(f"/collections/{COLLECTION}", json=body).raise_for_status()
        for field in ("card_id", "source", "niche"):
            self._qdrant.put(f"/collections/{COLLECTION}/index", json={"field_name": field, "field_schema": "keyword"})

    def load_cards(self) -> None:
        """Hydrate the metadata cache from Postgres (no chunk text, no vectors)."""
        rows = self._query(
            """SELECT c.id, c.name, c.one_liner, c.problem, c.customer, c.stage, c.published_at, c.source, c.url, c.fetched_at,
                      c.niche_tags,
                      COALESCE((SELECT json_agg(json_build_object(
                                    'platform', s.platform, 'url', s.url, 'fetched_at', s.fetched_at::date::text))
                                FROM card_sources s WHERE s.card_id = c.id), '[]'::json)
               FROM cards c"""
        )
        self.cards = {
            r[0]: {
                "id": r[0],
                "name": r[1],
                "summary": r[2],
                "problem": r[3],
                "customer": r[4],
                "stage": r[5],
                "published_at": r[6].isoformat() if r[6] else None,
                "source": r[7],
                "url": r[8],
                "fetched_at": r[9].isoformat() if r[9] else None,
                "niche_tags": list(r[10] or []),
                "sources": r[11],
            }
            for r in rows
        }
        version = self._query("SELECT value FROM kb_meta WHERE key = 'kb_index_version'")
        self.version = int(version[0][0]) if version else 0

    # ------------------------------------------------------------------ writes
    def add_cards(self, cards: list[dict[str, Any]]) -> int:
        """Insert or replace cards (Postgres first, then one batched Qdrant upsert). Idempotent by card id and chunk id."""
        points: list[dict[str, Any]] = []
        total = 0
        with self._lock:
            for card in cards:
                chunks = chunk_card(card)
                total += len(chunks)
                self._write_card(card, chunks)
                niche = (card.get("niche_tags") or ["general"])[0]
                for chunk in chunks:
                    points.append(
                        {
                            "id": point_id(chunk["chunk_id"]),
                            "vector": to_dense(self.embedder.embed(chunk["text"])),
                            "payload": {
                                "chunk_id": chunk["chunk_id"],
                                "card_id": card["id"],
                                "source": card["source"],
                                "niche": niche,
                                "published_at": card.get("published_at"),
                                "fetched_at": card.get("fetched_at"),
                            },
                        }
                    )
                kept = {k: v for k, v in card.items() if k not in ("text", "dedupe_key")}
                previous = self.cards.get(card["id"])
                if previous is not None:  # a content update never overwrites the niches M7 assigned
                    kept["niche_tags"] = previous.get("niche_tags", kept.get("niche_tags"))
                self.cards[card["id"]] = kept
            self._delete_stale_points(cards)
            self._df = None  # chunk contents changed: document frequencies are recomputed on the next search
            for start in range(0, len(points), UPSERT_BATCH):
                self._qdrant.put(
                    f"/collections/{COLLECTION}/points?wait=true", json={"points": points[start : start + UPSERT_BATCH]}
                ).raise_for_status()
            rows = self._query("UPDATE kb_meta SET value = (value::int + 1)::text WHERE key = 'kb_index_version' RETURNING value")
            self.version = int(rows[0][0]) if rows else self.version + 1
        return total

    def add_card(self, card: dict[str, Any]) -> int:
        return self.add_cards([card])

    def _write_card(self, card: dict[str, Any], chunks: list[dict[str, Any]]) -> None:
        niches = card.get("niche_tags") or ["general"]
        dedupe_key = card.get("dedupe_key") or hashlib.sha256(card["url"].encode("utf-8")).hexdigest()
        with self._pg.cursor() as cur:
            cur.execute("BEGIN")
            try:
                cur.execute("INSERT INTO niches (id, name) VALUES (%s, %s) ON CONFLICT DO NOTHING", (niches[0], niches[0]))
                cur.execute(
                    """INSERT INTO cards (id, name, one_liner, problem, customer, niche, stage, funding_usd, text, published_at, dedupe_key,
                                          source, url, fetched_at, niche_tags)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                       ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name, one_liner=EXCLUDED.one_liner, problem=EXCLUDED.problem,
                         customer=EXCLUDED.customer, stage=EXCLUDED.stage, text=EXCLUDED.text,
                         published_at=EXCLUDED.published_at, source=EXCLUDED.source, url=EXCLUDED.url, fetched_at=EXCLUDED.fetched_at""",
                    (
                        card["id"],
                        card["name"],
                        card.get("summary", ""),
                        card.get("problem", ""),
                        card.get("customer", ""),
                        niches[0],
                        card.get("stage", "unknown"),
                        card.get("funding_usd"),
                        card.get("text", ""),
                        card.get("published_at") or None,
                        dedupe_key,
                        card["source"],
                        card["url"],
                        card.get("fetched_at") or None,
                        list(niches),
                    ),
                )
                cur.execute("DELETE FROM card_sources WHERE card_id = %s", (card["id"],))
                for source in card.get("sources") or [
                    {"platform": card["source"], "url": card["url"], "fetched_at": card.get("fetched_at")}
                ]:
                    cur.execute(
                        "INSERT INTO card_sources (card_id, platform, url, fetched_at) "
                        "VALUES (%s,%s,%s,COALESCE(%s::timestamptz, now())) ON CONFLICT DO NOTHING",
                        (card["id"], source["platform"], source["url"], source.get("fetched_at")),
                    )
                cur.execute("DELETE FROM chunks WHERE card_id = %s", (card["id"],))
                psycopg2.extras.execute_values(
                    cur,
                    "INSERT INTO chunks (chunk_id, card_id, ord, text, date) VALUES %s",
                    [(c["chunk_id"], c["card_id"], c["ord"], c["text"], c["date"]) for c in chunks],
                )
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise

    def _delete_stale_points(self, cards: Iterable[dict[str, Any]]) -> None:
        """A re-chunked card may have fewer chunks than before: drop its old points before the new ones are upserted."""
        ids = [c["id"] for c in cards]
        if ids:
            body = {"filter": {"must": [{"key": "card_id", "match": {"any": ids}}]}}
            self._qdrant.post(f"/collections/{COLLECTION}/points/delete?wait=true", json=body).raise_for_status()

    def record_run(self, run: dict[str, Any]) -> None:
        keys = ("run_id", "source", "added", "dropped", "started_at", "finished_at")
        self._query(
            f"INSERT INTO ingestion_runs ({', '.join(keys)}) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (run_id) DO NOTHING",
            tuple(run[k] for k in keys),
        )

    # ------------------------------------------------------------------ storage hooks
    def _dense_ranked(self, query: str, allowed_cards: set[str] | None) -> list[str]:
        body: dict[str, Any] = {
            "vector": to_dense(self.embedder.embed(query)),
            "limit": TOP_DENSE,
            "with_payload": ["chunk_id"],
            "score_threshold": 0.0,
        }
        if allowed_cards is not None:
            body["filter"] = {"must": [{"key": "card_id", "match": {"any": sorted(allowed_cards)}}]}
        response = self._qdrant.post(f"/collections/{COLLECTION}/points/search", json=body)
        response.raise_for_status()
        return [hit["payload"]["chunk_id"] for hit in response.json()["result"]]

    def _document_frequencies(self) -> dict[str, int]:
        """lexeme -> number of chunks containing it (from ts_stat). Cached; recomputed after the chunk table changes."""
        if self._df is None:
            self._df = {word: int(n) for word, n in self._query("SELECT word, ndoc FROM ts_stat('SELECT tsv FROM chunks')")}
        return self._df

    def _query_lexemes(self, query: str) -> list[str]:
        """The query's most informative lexemes: stemmed by Postgres itself, stopwords dropped, unseen words dropped, rarest first."""
        rows = self._query("SELECT unnest(tsvector_to_array(to_tsvector('english', %s)))", (" ".join(raw_words(query)),))
        df = self._document_frequencies()
        lexemes = sorted({r[0] for r in rows if df.get(r[0])}, key=lambda w: (df[w], w))
        chosen: list[str] = []
        budget = 0
        for word in lexemes:  # rarest first, until the terms together could match about MAX_CANDIDATES chunks (always keep at least one)
            if chosen and (len(chosen) >= MAX_QUERY_TERMS or budget + df[word] > MAX_CANDIDATES):
                break
            chosen.append(word)
            budget += df[word]
        return chosen

    def _sparse_ranked(self, query: str, allowed_cards: set[str] | None) -> list[str]:
        """Top chunks by cover density (`ts_rank_cd`) over the query's rarest lexemes (OR).

        Ranking every chunk that matches a common word costs seconds (8.6 s for a sentence-long query); the rare terms carry the signal.
        """
        lexemes = self._query_lexemes(query)
        if not lexemes:
            return []
        tsquery = " | ".join(f"'{w}'" for w in lexemes)  # quoted lexemes are used as-is: no second round of stemming
        sql = "SELECT chunk_id FROM chunks, (SELECT %s::tsquery AS q) AS qq WHERE tsv @@ q"
        params: list[Any] = [tsquery]
        if allowed_cards is not None:
            sql += " AND card_id = ANY(%s)"
            params.append(sorted(allowed_cards))
        sql += " ORDER BY ts_rank_cd(tsv, q) DESC, chunk_id LIMIT %s"
        params.append(TOP_SPARSE)
        return [r[0] for r in self._query(sql, tuple(params))]

    def _chunks_for(self, chunk_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not chunk_ids:
            return {}
        rows = self._query("SELECT chunk_id, card_id, ord, text, date FROM chunks WHERE chunk_id = ANY(%s)", (chunk_ids,))
        return {
            r[0]: {"chunk_id": r[0], "card_id": r[1], "ord": r[2], "text": r[3], "date": r[4].isoformat() if r[4] else None} for r in rows
        }

    def chunk_count(self) -> int:
        return int(self._query("SELECT count(*) FROM chunks")[0][0])

    def get_card(self, card_id: str) -> dict[str, Any] | None:
        card = self.cards.get(card_id)
        if card is None:
            return None
        rows = self._query("SELECT text FROM cards WHERE id = %s", (card_id,))
        return {**card, "text": rows[0][0] if rows else ""}
