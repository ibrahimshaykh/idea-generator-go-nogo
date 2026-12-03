import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from schemas.models import Strict, TraceRecord

from .metrics import distribution, summarize, total_variation
from .registry import index
from .replay import replay
from .traces import RUN_ID, TraceFiles, TraceIndex

LOG = logging.getLogger(__name__)


class Drift(Strict):
    kind: str = "kb_freshness"
    report: dict


class Runtime:
    def __init__(self, files: TraceFiles, database: TraceIndex, redis: Redis, registry: dict, engine_url: str):
        self.files = files
        self.database = database
        self.redis = redis
        self.registry = registry
        self.engine_url = engine_url
        self.queue: asyncio.Queue[TraceRecord | None] = asyncio.Queue(maxsize=128)
        self.trace_dropped = 0
        self.drift_dir = files.root / "drift"
        self.drift_dir.mkdir(exist_ok=True)
        self.drift_lock = asyncio.Lock()

    def write(self, record: TraceRecord, metadata_only: bool = False) -> None:
        self.files.append(record, metadata_only=metadata_only)
        try:
            self.database.write(record.run_id, self.files.read(record.run_id))
        except SQLAlchemyError:
            LOG.warning("Trace index unavailable for %s; JSONL is available", record.run_id)

    async def drain(self) -> None:
        while True:
            record = await self.queue.get()
            if record is None:
                return
            try:
                await asyncio.to_thread(self.write, record)
            except (OSError, ValueError):
                LOG.exception("Could not persist trace metadata for %s", record.run_id)

    def drift(self, report: dict) -> dict:
        logs = sorted(self.drift_dir.glob("*.json"))
        previous = json.loads(logs[-1].read_text(encoding="utf-8")) if logs else {}
        rows = self.files.recent()
        current = distribution(rows)
        delta = total_variation(current, previous.get("verdict_distribution", {}))
        niches = report.get("per_niche", report.get("by_niche", report.get("niches", {})))
        sources = report.get("per_source", report.get("by_source", report.get("sources", {})))
        old_niches = previous.get("niches", {})
        now = datetime.now(UTC)
        value = {
            "generated_at": now.isoformat(), "sources": sources, "stale_sources": report.get("stale_sources", []),
            "niches": niches, "coverage_below_30": [name for name, stats in niches.items() if stats.get("n", 0) < 30],
            "new_niches": sorted(niches.keys() - old_niches.keys()), "lost_niches": sorted(old_niches.keys() - niches.keys()),
            "verdict_distribution": current, "total_variation": delta, "distribution_alert": delta is not None and delta > .15,
            "retrieval_delta": report.get("retrieval_delta"), "kb_index_version": report.get("kb_index_version"),
        }
        filename = self.drift_dir / now.strftime("%Y%m%d-%H%M%S-%f")
        filename.with_suffix(".json").write_text(json.dumps(value, indent=2), encoding="utf-8")
        filename.with_suffix(".md").write_text(
            "# Drift report\n\n" + f"Stale sources: {', '.join(value['stale_sources']) or 'none'}\n\n"
            + f"Verdict distribution change: {delta if delta is not None else 'no comparison yet'}\n", encoding="utf-8",
        )
        return value


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    url = make_url(os.environ["DATABASE_URL"])
    if url.password is None and "POSTGRES_PASSWORD" in os.environ:
        url = url.set(password=os.environ["POSTGRES_PASSWORD"])
    trace_root = Path(os.getenv("TRACE_DIR", "traces"))
    registry_file = Path("registry/index.json")
    entries = json.loads(registry_file.read_text(encoding="utf-8")) if registry_file.exists() else index(Path("."))
    redis = Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2, socket_connect_timeout=2)
    ops = Runtime(TraceFiles(trace_root), TraceIndex(url), redis, entries, os.environ["VERDICT_URL"])
    application.state.ops = ops
    worker = asyncio.create_task(ops.drain())
    try:
        yield
    finally:
        await ops.queue.put(None)
        await worker
        await redis.aclose()
        ops.database.close()


app = FastAPI(title="agentops", lifespan=lifespan)


def runtime(request: Request) -> Runtime:
    return request.app.state.ops


def failure(status: int, code: str, message: str):
    return JSONResponse({"error": {"code": code, "message": message, "request_id": "", "details": {}}}, status_code=status)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "agentops"}


@app.get("/ready")
async def ready(request: Request):
    ops = runtime(request)
    try:
        if await asyncio.to_thread(ops.files.writable) and await asyncio.to_thread(ops.database.ping) and await ops.redis.ping():
            return {"ready": True}
    except (OSError, SQLAlchemyError, RedisError):
        pass
    return failure(503, "NOT_READY", "Trace storage, Postgres or Redis is unavailable")


@app.post("/trace", status_code=202)
async def submit(record: TraceRecord, request: Request):
    if not RUN_ID.fullmatch(record.run_id):
        return failure(422, "VALIDATION_ERROR", "Invalid run ID")
    if len(record.input) + len(record.output) > 2 * 1024 * 1024:
        return failure(413, "BODY_TOO_LARGE", "Trace payload exceeded its size limit")
    ops = runtime(request)
    try:
        ops.queue.put_nowait(record)
    except asyncio.QueueFull:
        ops.trace_dropped += 1
        await asyncio.to_thread(ops.write, record, True)
    return {"accepted": True}


@app.get("/runs/{run_id}/trace")
async def history(run_id: str, request: Request):
    if not RUN_ID.fullmatch(run_id):
        return failure(422, "VALIDATION_ERROR", "Invalid run ID")
    records = await asyncio.to_thread(runtime(request).files.read, run_id)
    if not records:
        return failure(404, "NOT_FOUND", "Run trace not found")
    return {"run_id": run_id, "records": records}


@app.get("/runs/{run_id}/budget")
async def budget(run_id: str, request: Request):
    if not RUN_ID.fullmatch(run_id):
        return failure(422, "VALIDATION_ERROR", "Invalid run ID")
    counters = ("tokens", "pages", "steps", "cost_micro_usd")
    result = await runtime(request).redis.mget([f"v1:budget:{run_id}:{name}" for name in counters])
    return {"run_id": run_id, "spent": {name: int(value or 0) for name, value in zip(counters, result)}}


@app.post("/replay/{run_id}")
async def replay_run(run_id: str, request: Request, from_step: Annotated[int, Query(ge=0)] = 0):
    ops = runtime(request)
    try:
        return await replay(ops.files, run_id, ops.engine_url, from_step)
    except ValueError as exc:
        return failure(404, "NOT_FOUND", str(exc))
    except httpx.HTTPError:
        return failure(502, "UPSTREAM_ERROR", "The verdict engine could not replay the recorded decision")


@app.get("/registry/{kind}/{name}")
async def registry(kind: str, name: str, request: Request):
    entry = runtime(request).registry.get(f"{kind}/{name}")
    return entry if entry is not None else failure(404, "NOT_FOUND", "Registry entry not found")


@app.post("/drift")
async def create_drift(body: Drift, request: Request):
    ops = runtime(request)
    async with ops.drift_lock:
        return await asyncio.to_thread(ops.drift, body.report)


@app.get("/drift")
async def latest_drift(request: Request):
    paths = sorted(runtime(request).drift_dir.glob("*.json"))
    if not paths:
        return failure(404, "NOT_FOUND", "No drift report yet")
    return json.loads(await asyncio.to_thread(paths[-1].read_text, encoding="utf-8"))


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics(request: Request):
    ops = runtime(request)
    data = summarize(await asyncio.to_thread(ops.files.recent))
    lines = [f"trace_dropped_total {ops.trace_dropped}", f"run_cost_usd {data['cost_per_verdict_usd']}",
             f"trace_cache_hit_rate {data['cache_hit_rate']}", f"model_fallback_total {data['model_fallbacks']}",
             f"blocked_injections_total {data['blocked_injections']}", f"budget_stops_total {data['budget_stops']}"]
    lines.extend(f'approvals_total{{decision="{name}"}} {value}' for name, value in data["approvals"].items())
    return "\n".join(lines) + "\n"


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    ops = runtime(request)
    rows = await asyncio.to_thread(ops.files.recent)
    stats = summarize(rows)
    sections = "".join(f"<dt>{escape(key.replace('_', ' '))}</dt><dd>{escape(str(value))}</dd>" for key, value in stats.items())
    ids = list(dict.fromkeys(row["run_id"] for row in rows))[:25]
    links = "".join(f'<li><a href="/runs/{escape(run_id)}/trace">{escape(run_id)}</a></li>' for run_id in ids)
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>AgentOps</title>
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <style>body{{font:16px system-ui;background:#f5f4ed;color:#213a2b;max-width:850px;margin:3rem auto;padding:1rem}}
    dt{{font-weight:700}}dd{{margin:0 0 .9rem;overflow-wrap:anywhere}}a{{color:#245643}}</style>
    <main><h1>AgentOps</h1><dl>{sections}</dl><h2>Recent runs</h2><ul>{links}</ul><a href="/drift">Latest drift report</a></main></html>'''
