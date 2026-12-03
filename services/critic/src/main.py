import os
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import Field

from schemas.models import Strict

from .rails import action_rail, content_rail, input_rail
from .support import Claim, Critic


class Check(Strict):
    claims: list[Claim] = Field(min_length=1, max_length=10)
    run_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")


class Text(Strict):
    text: str = Field(min_length=1, max_length=4000)


class Content(Strict):
    text: str = Field(max_length=1_048_576)
    source_url: str | None = Field(default=None, max_length=4096)
    evidence_id: str | None = Field(default=None, max_length=100)


class Action(Strict):
    action: str = Field(max_length=150)
    estimated_cost_usd: float = Field(ge=0)
    spent_usd: float = Field(ge=0)
    caps: dict[str, float]


def create_app() -> FastAPI:
    blocked: Counter[str] = Counter()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        critic = Critic(os.environ["KB_URL"], os.getenv("ENTAILMENT_URL"))
        budgets = Path(os.getenv("BUDGETS_FILE", "config/budgets.yaml"))
        application.state.critic = critic
        application.state.policy = yaml.safe_load(budgets.read_text(encoding="utf-8"))
        try:
            yield
        finally:
            await critic.close()

    app = FastAPI(title="critic", lifespan=lifespan)

    @app.exception_handler(httpx.HTTPError)
    async def upstream_error(request: Request, exc: httpx.HTTPError):
        return JSONResponse({"error": {
            "code": "UPSTREAM_ERROR", "message": "The evidence service could not be read",
            "request_id": request.headers.get("X-Request-Id", ""), "details": {},
        }}, status_code=502)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "critic"}

    @app.get("/ready")
    async def ready(request: Request):
        critic = request.app.state.critic
        try:
            result = await critic.client.get(f"{critic.kb}/ready")
            if result.is_success:
                return {"ready": True}
        except httpx.HTTPError:
            pass
        return JSONResponse({"ready": False, "details": {"failing": ["kb"]}}, status_code=503)

    @app.post("/check")
    async def check(body: Check, request: Request):
        return {"results": await request.app.state.critic.check(body.claims, body.run_id)}

    @app.post("/guard/input")
    async def guard_input(body: Text):
        result = input_rail(body.text)
        if not result["allowed"]:
            blocked["input"] += 1
        return result

    @app.post("/guard/content")
    async def guard_content(body: Content):
        result = content_rail(body.text)
        if not result["allowed"]:
            blocked[result["rule"]] += 1
        return result

    @app.post("/guard/action")
    async def guard_action(body: Action, request: Request):
        policy = request.app.state.policy
        cap = body.caps.get("max_cost_usd", policy["validate"]["max_cost_usd"])
        return action_rail(body.estimated_cost_usd, body.spent_usd, cap, policy["approval_required_above_usd"])

    @app.get("/metrics", response_class=PlainTextResponse)
    async def metrics():
        return "".join(f'blocked_injections_total{{rule="{rule}"}} {total}\n' for rule, total in sorted(blocked.items()))

    return app


app = create_app()
