"""Rebuild every Qdrant vector from the chunks in Postgres with the configured EMBEDDER: `python -m src.reembed`.
Run after changing EMBEDDER. Point ids are stable, so vectors are replaced in place and the run can be repeated.
With EMBEDDER=bge this takes about an hour for 7,000 chunks on a laptop CPU."""

from __future__ import annotations

import os

from .embed import to_dense
from .main import build_embedder
from .pg import COLLECTION, UPSERT_BATCH, PgIndex, point_id
from .rerank import LexicalReranker


def main() -> None:
    dsn = os.environ.get("KB_DSN") or (
        f"host={os.environ.get('POSTGRES_HOST', 'postgres')} dbname={os.environ.get('POSTGRES_DB', 'idea_validator')} "
        f"user={os.environ.get('POSTGRES_USER', 'app')} password={os.environ['POSTGRES_PASSWORD']}"
    )
    embedder = build_embedder(os.environ.get("EMBEDDER", "hashing"))
    index = PgIndex(dsn, os.environ.get("QDRANT_URL", "http://qdrant:6333"), embedder, LexicalReranker())
    rows = index._query(
        "SELECT ch.chunk_id, ch.card_id, ch.text, c.source, c.niche, c.published_at::text, c.fetched_at::text "
        "FROM chunks ch JOIN cards c ON c.id = ch.card_id ORDER BY ch.chunk_id"
    )
    keys = ("chunk_id", "card_id", "source", "niche", "published_at", "fetched_at")
    for start in range(0, len(rows), UPSERT_BATCH):
        points = [
            {"id": point_id(r[0]), "vector": to_dense(embedder.embed(r[2])), "payload": dict(zip(keys, (r[0], r[1], *r[3:])))}
            for r in rows[start : start + UPSERT_BATCH]
        ]
        index._qdrant.put(f"/collections/{COLLECTION}/points?wait=true", json={"points": points}).raise_for_status()
        print(f"{start + len(points)}/{len(rows)}", flush=True)
    index._query("UPDATE kb_meta SET value = (value::int + 1)::text WHERE key = 'kb_index_version'")
    print(f"done: {len(rows)} chunks embedded with {embedder.name}")


if __name__ == "__main__":
    main()
