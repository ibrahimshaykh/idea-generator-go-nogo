import argparse
import asyncio
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import Field
from redis.exceptions import RedisError

from schemas.models import Strict

from .scout import SOURCES, Circuit, FetchBudgetExceeded, Scout


class ScoutRequest(Strict):
    source: Literal["hackernews", "hn", "github", "reddit", "all"]
    query: str | None = Field(default=None, max_length=80)
    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")


@asynccontextmanager
async def running() -> AsyncIterator[Scout]:
    circuit = Circuit(os.environ["REDIS_URL"])
    scout = Scout(os.environ["TOOLS_URL"], os.environ["KB_URL"], circuit)
    try:
        yield scout
    finally:
        await scout.close()
        await circuit.close()


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    async with running() as scout:
        application.state.scout = scout
        yield


app = FastAPI(title="scouts", lifespan=lifespan)


@app.exception_handler(FetchBudgetExceeded)
async def budget_error(request: Request, exc: FetchBudgetExceeded):
    return JSONResponse({"error": {
        "code": "BUDGET_EXCEEDED", "message": str(exc),
        "request_id": request.headers.get("X-Request-Id", ""), "details": {},
    }}, status_code=402)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "scouts"}


@app.get("/ready")
async def ready(request: Request):
    scout = request.app.state.scout
    try:
        results = await asyncio.gather(
            scout.circuit.ping(), scout.client.get(f"{scout.tools}/ready"), scout.client.get(f"{scout.kb}/ready"),
            return_exceptions=True,
        )
        missing = [name for name, result in zip(("redis", "tools", "kb"), results)
                   if isinstance(result, BaseException) or not getattr(result, "is_success", result)]
    except RedisError:
        missing = ["redis"]
    if missing:
        return JSONResponse({"error": {
            "code": "NOT_READY", "message": "A scout dependency is unavailable",
            "request_id": request.headers.get("X-Request-Id", ""), "details": {"failing": missing},
        }}, status_code=503)
    return {"ready": True}


@app.post("/scout")
async def scout_run(body: ScoutRequest, request: Request):
    return await request.app.state.scout.run(body.source, body.query, body.run_id)


async def scheduled(source: str) -> int:
    async with running() as scout:
        try:
            result = await scout.run(source, None, f"run_scout_{uuid4().hex}")
        except FetchBudgetExceeded as exc:
            result = {"status": "stopped_budget", "reason": str(exc)}
    print(json.dumps(result))
    return int(result["status"] != "ok")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", choices=SOURCES, required=True)
    raise SystemExit(asyncio.run(scheduled(parser.parse_args().source)))
