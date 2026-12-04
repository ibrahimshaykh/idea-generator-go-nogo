import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import Field
from redis.exceptions import RedisError

from schemas.models import Strict

from .fetch import FetchError, ToolFetch
from .storage import ToolStorage


class FetchRequest(Strict):
    url: str = Field(min_length=1, max_length=4096)
    source: Literal[
        "hn", "hackernews", "github", "reddit", "web", "api.github.com", "dev.to", "hn.algolia.com", "raw.githubusercontent.com",
    ]
    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        allowlist = Path(os.getenv("ALLOWLIST_FILE", "config/allowlist.yaml"))
        budgets = Path(os.getenv("BUDGETS_FILE", "config/budgets.yaml"))
        store = ToolStorage(os.environ["REDIS_URL"])
        service = ToolFetch(store, yaml.safe_load(allowlist.read_text()), yaml.safe_load(budgets.read_text()))
        application.state.tools = service
        try:
            yield
        finally:
            await service.close()
            await store.close()

    app = FastAPI(title="tools", lifespan=lifespan)

    @app.exception_handler(FetchError)
    async def fetch_error(request: Request, exc: FetchError):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
        return JSONResponse({"error": {
            "code": exc.code, "message": str(exc), "request_id": request.headers.get("X-Request-Id", f"req_{uuid4().hex}"), "details": {},
        }}, status_code=exc.status, headers=headers)

    @app.exception_handler(RedisError)
    async def storage_error(request: Request, exc: RedisError):
        return await fetch_error(request, FetchError(503, "NOT_READY", "Tool cache and budget storage unavailable"))

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "tools"}

    @app.get("/ready")
    async def ready(request: Request):
        if not await request.app.state.tools.store.ping():
            raise FetchError(503, "NOT_READY", "Tool cache and budget storage unavailable")
        return {"ready": True}

    @app.post("/fetch")
    async def fetch(body: FetchRequest, request: Request):
        return await request.app.state.tools.fetch(body.url, body.source, body.run_id)

    @app.get("/metrics", response_class=PlainTextResponse)
    async def metrics(request: Request):
        tool = request.app.state.tools
        lines = []
        for name, tag, counter in (
            ("cache_hits_total", "kind", tool.hits), ("cache_misses_total", "kind", tool.misses),
            ("blocked_injections_total", "rule", tool.blocked),
        ):
            lines.append(f"# TYPE {name} counter")
            lines.extend(f'{name}{{{tag}="{value}"}} {count}' for value, count in sorted(counter.items()))
        return "\n".join(lines) + "\n"

    return app


app = create_app()
