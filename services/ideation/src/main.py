import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import Field, ValidationError

from schemas.models import Strict, StudentProfile
from services.orchestrator.src.state import COST_UNIT
from services.orchestrator.src.storage import Store

from .debate import Debate, Gap, OverBudget


class RequestBody(Strict):
    profile: StudentProfile
    niche: str | None = Field(default=None, max_length=80)
    gaps: list[Gap] = Field(max_length=100)
    max_rounds: int = Field(default=3, ge=1, le=3)
    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    path = Path(os.getenv("BUDGETS_FILE", "config/budgets.yaml"))
    policy = yaml.safe_load(path.read_text(encoding="utf-8"))["discover"]
    caps = {"steps": policy["max_steps"], "pages": policy["max_pages"], "tokens": policy["max_tokens"],
            "cost_micro_usd": round(policy["max_cost_usd"] * COST_UNIT)}
    store = Store(os.environ["REDIS_URL"])
    app.state.debate = Debate(os.environ["KB_URL"], os.getenv("CRITIC_URL"), os.getenv("HOSTED_MODEL_URL"), (store, caps))
    app.state.store = store
    try:
        yield
    finally:
        await app.state.debate.close()
        await store.close()


app = FastAPI(title="ideation", lifespan=lifespan)


def error(status: int, code: str, message: str):
    return JSONResponse({"error": {"code": code, "message": message, "request_id": "", "details": {}}}, status_code=status)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "ideation"}


@app.get("/ready")
async def ready(request: Request):
    engine = request.app.state.debate
    try:
        upstream = await engine.client.get(f"{engine.kb}/ready")
        if upstream.is_success and await request.app.state.store.ping():
            return {"ready": True}
    except httpx.HTTPError:
        pass
    return error(503, "NOT_READY", "Evidence or budget storage unavailable")


@app.post("/debate")
async def debate(body: RequestBody, request: Request):
    try:
        gaps = [gap for gap in body.gaps if not body.niche or gap.niche == body.niche]
        return await request.app.state.debate.debate(body.profile, gaps, body.max_rounds, body.run_id)
    except OverBudget as exc:
        return error(402, "BUDGET_EXCEEDED", f"Discover reached the {exc} cap")
    except (httpx.HTTPError, ValidationError, ValueError, KeyError):
        return error(502, "UPSTREAM_ERROR", "Could not complete the evidence-backed debate")
