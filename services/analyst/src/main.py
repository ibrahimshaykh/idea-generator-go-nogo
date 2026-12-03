"""M7 niche and trend analyst service (port 8021): named niches, monthly series, trend status and the gap list that feeds M8 and M9.

The first computation runs in the background at start-up (about a minute for 2,000 cards); `/ready` reports `computing` until it
is done, and `empty` when no niche could be formed. `POST /recompute` is idempotent and deterministic: the same cards produce the
same niches, names and gap ids."""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from .analysis import analyse
from .store import PgStore, SnapshotSource, Source

SERVICE = "analyst"


def build_source() -> Source:
    if os.environ.get("ANALYST_SOURCE", "pg") == "snapshot":
        return SnapshotSource(Path(os.environ.get("SNAPSHOT_DIR", "data/snapshot")))
    dsn = os.environ.get("KB_DSN") or (
        f"host={os.environ.get('POSTGRES_HOST', 'postgres')} dbname={os.environ.get('POSTGRES_DB', 'idea_validator')} "
        f"user={os.environ.get('POSTGRES_USER', 'app')} password={os.environ['POSTGRES_PASSWORD']}"
    )
    return PgStore(dsn)


def notify_kb(url: str) -> None:
    import httpx

    try:
        httpx.post(f"{url.rstrip('/')}/admin/reload", timeout=30)
    except httpx.HTTPError:
        pass  # the KB picks the new niches up at its next restart; M7's own answers are already correct


def create_app(source: Source | None = None, today: Callable[[], date] = date.today, autostart: bool = True, kb_url: str = "") -> FastAPI:
    app = FastAPI(title=SERVICE)
    state: dict[str, Any] = {"result": None, "computing": False, "error": "", "source": source}
    lock = threading.Lock()

    def src() -> Source:
        if state["source"] is None:
            state["source"] = build_source()
        return cast(Source, state["source"])

    def compute() -> None:
        try:
            cards = src().load_cards()
            result = analyse(cards, today())
            src().save(result)
            state.update(result=result, error="")
            if kb_url:
                notify_kb(kb_url)
        except Exception as exc:  # noqa: BLE001 (any failure must surface through /ready, never kill the thread silently)
            state["error"] = f"{type(exc).__name__}: {exc}"[:300]
        finally:
            state["computing"] = False

    def start() -> bool:
        with lock:
            if state["computing"]:
                return False
            state["computing"] = True
        threading.Thread(target=compute, daemon=True).start()
        return True

    @app.on_event("startup")
    def _startup() -> None:
        if autostart:
            start()

    def result() -> dict[str, Any]:
        if state["result"] is None:
            raise HTTPException(
                status_code=503,
                detail="niches are not computed yet" if state["computing"] else f"no result ({state['error'] or 'not started'})",
            )
        return state["result"]

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> JSONResponse:
        r = state["result"]
        body = {
            "ready": r is not None,
            "computing": state["computing"],
            "empty": bool(r is not None and not r["niches"]),
            "error": state["error"],
        }
        return JSONResponse(body, status_code=200 if r is not None else 503)

    @app.post("/recompute", status_code=202)
    def recompute() -> dict[str, Any]:
        return {"started": start(), "computing": True}

    @app.get("/niches")
    def niches(status: str | None = Query(default=None, pattern="^(rising|flat|saturated)$")) -> dict[str, Any]:
        rows = [
            {k: v for k, v in n.items() if k not in ("series", "top_cards", "terms")}
            for n in result()["niches"]
            if not status or n["status"] == status
        ]
        return {"niches": rows, "n_misc": len(result()["misc"]), "computed_for": result()["computed_for"]}

    @app.get("/niches/{niche_id}")
    def niche(niche_id: str) -> dict[str, Any]:
        for n in result()["niches"]:
            if n["id"] == niche_id:
                return n
        raise HTTPException(status_code=404, detail=f"niche {niche_id} not found")

    @app.get("/gaps")
    def gaps(niche: str | None = None, limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
        rows = [g for g in result()["gaps"] if not niche or g["niche"] == niche]
        return {"gaps": rows[:limit], "total": len(rows)}

    @app.get("/features")
    def features(niche: str) -> dict[str, Any]:
        for n in result()["niches"]:
            if n["id"] == niche:
                return {"niche": niche, **n["features"], "status": n["status"]}
        raise HTTPException(status_code=404, detail=f"niche {niche} not found")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        code = {404: "NOT_FOUND", 503: "NOT_READY"}.get(exc.status_code, "ERROR")
        return JSONResponse(
            status_code=exc.status_code, content={"error": {"code": code, "message": str(exc.detail), "request_id": "", "details": {}}}
        )

    return app


app = create_app(kb_url=os.environ.get("KB_URL", ""))
