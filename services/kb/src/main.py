"""M6 knowledge base service (port 8020): hybrid search with reranking, card ids for citations, freshness and coverage, idempotent ingest.

Backend (env KB_BACKEND): `memory` (default; loads data/snapshot at start) or `pg` (Postgres is authoritative, Qdrant holds the vectors).
Models (env EMBEDDER / RERANKER): `hashing` / `lexical` (default, deterministic, no downloads) or `bge` / `cross-encoder` (production).
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from schemas.models import IdeaCard

from .embed import BgeEmbedder, Embedder, HashingEmbedder
from .index import DEFAULT_K, MAX_K, MemoryIndex
from .rerank import CrossEncoderReranker, LexicalReranker, Reranker

SERVICE = "kb"


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date_from: str | None = None
    date_to: str | None = None
    source: list[str] = Field(default_factory=list)
    niche: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=1000)
    filters: Filters | None = None
    k: int = Field(default=DEFAULT_K, ge=1, le=MAX_K)
    run_id: str = ""


class IngestCard(IdeaCard):
    """An IdeaCard plus the ingestion bookkeeping: `dedupe_key` and the `card_sources` rows (one per platform it was seen on)."""

    dedupe_key: str | None = None
    sources: list[dict[str, str]] = Field(default_factory=list)


class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cards: list[IngestCard]
    source: str = ""
    run_id: str = ""


class IngestionRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    added: int = Field(ge=0)
    dropped: int = Field(ge=0)
    started_at: datetime
    finished_at: datetime


class CompetitorCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    names: list[str] = Field(min_length=1, max_length=50)


def build_embedder(name: str) -> Embedder:
    return BgeEmbedder() if name == "bge" else HashingEmbedder()


def build_reranker(name: str) -> Reranker:
    return CrossEncoderReranker() if name == "cross-encoder" else LexicalReranker()


def fingerprint(card: dict[str, Any]) -> str:
    keep = {
        k: card.get(k) for k in ("name", "summary", "problem", "customer", "text", "url", "published_at")
    }  # niche tags are M7's output, not content
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def load_snapshot(index: MemoryIndex, directory: Path) -> int:
    path = directory / "cards.jsonl"
    if not path.exists():
        return 0
    count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            data = json.loads(line)
            data.pop("dedupe_key", None)
            index.add_card(data)
            count += 1
    return count


def create_app(index: MemoryIndex | None = None) -> FastAPI:
    app = FastAPI(title=SERVICE)
    state: dict[str, Any] = {"index": index, "loaded": 0}

    def get_index() -> MemoryIndex:
        if state["index"] is None:
            embedder, reranker = (
                build_embedder(os.environ.get("EMBEDDER", "hashing")),
                build_reranker(os.environ.get("RERANKER", "lexical")),
            )
            if os.environ.get("KB_BACKEND", "memory") == "pg":
                from .pg import PgIndex  # imported lazily: the memory backend (CI, retrieval gate) needs neither psycopg2 nor httpx

                dsn = os.environ.get("KB_DSN") or (
                    f"host={os.environ.get('POSTGRES_HOST', 'postgres')} dbname={os.environ.get('POSTGRES_DB', 'idea_validator')} "
                    f"user={os.environ.get('POSTGRES_USER', 'app')} password={os.environ['POSTGRES_PASSWORD']}"
                )
                state["index"] = PgIndex(dsn, os.environ.get("QDRANT_URL", "http://qdrant:6333"), embedder, reranker)
            else:
                idx = MemoryIndex(embedder, reranker)
                snapshot = os.environ.get("SNAPSHOT_DIR", "")
                if snapshot:
                    state["loaded"] = load_snapshot(idx, Path(snapshot))
                state["index"] = idx
        return cast(MemoryIndex, state["index"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = {"errors": [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]}
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "invalid request", "request_id": "", "details": details}},
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        code = {404: "NOT_FOUND"}.get(exc.status_code, "ERROR")
        return JSONResponse(
            status_code=exc.status_code, content={"error": {"code": code, "message": str(exc.detail), "request_id": "", "details": {}}}
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> dict[str, Any]:
        idx = get_index()
        return {
            "ready": True,
            "backend": idx.backend,
            "cards": len(idx.cards),
            "empty": not idx.cards,
            "embedder": idx.embedder.name,
            "reranker": idx.reranker.name,
        }

    @app.post("/search")
    def search(body: SearchRequest) -> dict[str, Any]:
        f = body.filters or Filters()
        return get_index().search(
            body.query, k=body.k, date_from=f.date_from, date_to=f.date_to, source=f.source or None, niche=f.niche or None
        )

    @app.get("/stats")
    def stats() -> dict[str, Any]:
        return get_index().stats()

    @app.get("/cards/{card_id}")
    def get_card(card_id: str) -> dict[str, Any]:
        card = get_index().get_card(card_id)
        if card is None:
            raise HTTPException(status_code=404, detail=f"card {card_id} not found")
        return card

    @app.get("/cards")
    def cards_by_name(name: str) -> dict[str, Any]:
        return {"cards": [{"id": c["id"], "name": c["name"], "url": c["url"]} for c in get_index().find_by_name(name)]}

    @app.post("/competitors/check")
    def competitors(body: CompetitorCheck) -> dict[str, Any]:
        return get_index().check_competitors(body.names)

    @app.post("/admin/reload")
    def reload() -> dict[str, Any]:
        """Re-read card metadata from Postgres (M7 rewrites niches and niche tags). A no-op for the in-memory backend."""
        idx = get_index()
        if hasattr(idx, "load_cards") and idx.backend == "pg":
            idx.load_cards()
        return {"reloaded": idx.backend == "pg", "cards": len(idx.cards), "kb_index_version": idx.version}

    @app.post("/ingest")
    def ingest(body: IngestRequest) -> dict[str, Any]:
        idx = get_index()
        added = updated = duplicates = 0
        for card in body.cards:
            data = card.model_dump(mode="json")
            if not data["sources"]:
                data["sources"] = [{"platform": data["source"], "url": data["url"], "fetched_at": str(data["fetched_at"])}]
            existing = idx.get_card(data["id"])
            if existing is not None and fingerprint(existing) == fingerprint(data):
                duplicates += 1  # idempotent: the same card again changes nothing (and does not bump the index version)
                continue
            idx.add_card(data)
            if existing is None:
                added += 1
            else:
                updated += 1
        return {
            "added": added,
            "updated": updated,
            "dropped": 0,
            "duplicates": duplicates,
            "received": len(body.cards),
            "cards": len(idx.cards),
            "kb_index_version": idx.version,
        }

    @app.post("/runs")
    def record_run(body: IngestionRun) -> dict[str, Any]:
        get_index().record_run(body.model_dump())
        return {"recorded": body.run_id}

    return app


app = create_app()
