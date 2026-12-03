import asyncio
import json
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

import yaml
from fastapi import FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from redis.exceptions import RedisError

from schemas.models import Dimension, Strict

from .state import TERMINAL
from .storage import Store
from .transport import BackendError, Backends
from .workflow import BudgetExhausted, Workflow

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")]


class Validate(Strict):
    idea_text: str = Field(min_length=20, max_length=4000)
    idea_id: Identifier | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)


class Discover(Strict):
    niche: str | None = Field(default=None, min_length=1, max_length=80)
    max_ideas: int = Field(default=5, ge=1, le=10)


class Change(Strict):
    dimension: Dimension
    new_score: float = Field(ge=0, le=5)


class WhatIf(Strict):
    idea_id: Identifier
    change_index: int | None = Field(default=None, ge=0)
    apply: Change


class RunRequest(Strict):
    kind: Literal["validate", "discover", "whatif"]
    user_id: Identifier
    payload: dict


class Answer(Strict):
    question_id: Identifier
    answer: str = Field(min_length=1, max_length=4000)


class Decision(Strict):
    approval_id: Identifier
    decision: Literal["approved", "declined"]


class Challenge(Strict):
    claim_id: str = Field(min_length=1, max_length=200)
    dimension: Dimension
    text: str = Field(min_length=1, max_length=4000)


PAYLOADS: dict[str, type[BaseModel]] = {"validate": Validate, "discover": Discover, "whatif": WhatIf}


def config(variable: str, filename: str) -> dict:
    return yaml.safe_load(Path(os.environ.get(variable, f"config/{filename}")).read_text(encoding="utf-8"))


def create_app(workflow: Workflow | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        if workflow is None:
            policy = config("BUDGETS_FILE", "budgets.yaml")
            runner = Workflow(
                Store(os.environ["REDIS_URL"]), Backends.from_env(policy), policy,
                config("RUBRIC_VERSIONS_FILE", "rubric_versions.yaml")["rubric_set"], config("WEIGHTS_FILE", "weights.yaml")["version"],
            )
        else:
            runner = workflow
        application.state.workflow = runner
        try:
            yield
        finally:
            await runner.close()

    app = FastAPI(title="orchestrator", lifespan=lifespan)

    def runner(request: Request) -> Workflow:
        return request.app.state.workflow

    @app.exception_handler(BackendError)
    async def upstream_error(request: Request, exc: BackendError):
        return JSONResponse({"error": {
            "code": exc.code, "message": str(exc), "request_id": request.headers.get("X-Request-Id", f"req_{uuid4().hex}"), "details": {},
        }}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def invalid_request(request: Request, exc: ValidationError | RequestValidationError):
        fields = [{"field": ".".join(map(str, item["loc"])), "message": item["msg"]} for item in exc.errors()]
        return JSONResponse({"error": {
            "code": "VALIDATION_ERROR", "message": "Invalid request",
            "request_id": request.headers.get("X-Request-Id", f"req_{uuid4().hex}"),
            "details": {"fields": fields},
        }}, status_code=422)

    @app.exception_handler(RedisError)
    async def unavailable(request: Request, exc: RedisError):
        return await upstream_error(request, BackendError(503, "NOT_READY", "Run storage unavailable"))

    @app.exception_handler(BudgetExhausted)
    async def over_budget(request: Request, exc: BudgetExhausted):
        return await upstream_error(request, BackendError(402, "BUDGET_EXCEEDED", f"Run reached its {exc} cap"))

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "orchestrator"}

    @app.get("/ready")
    async def ready(request: Request):
        work = runner(request)
        services = ("persistence", "kb", "verdict", "validators")
        checks = await asyncio.gather(
            work.store.ping(), *(work.backends.call(name, "GET", "/ready") for name in services), return_exceptions=True,
        )
        failures = [name for name, result in zip(("redis", *services), checks) if isinstance(result, BaseException) or result is False]
        if failures:
            return JSONResponse({"error": {
                "code": "NOT_READY", "message": "A required service is unavailable",
                "request_id": request.headers.get("X-Request-Id", f"req_{uuid4().hex}"), "details": {"failing": failures},
            }}, status_code=503)
        return {"ready": True}

    @app.post("/run", status_code=202)
    async def start(body: RunRequest, request: Request, response: Response):
        work = runner(request)
        parsed = PAYLOADS[body.kind].model_validate(body.payload)
        run = await work.prepare(body.kind, body.user_id, parsed.model_dump(mode="json", exclude_none=True))
        work.schedule(run)
        response.headers["X-Run-Id"] = run.run_id
        result: dict[str, str | int | None] = {"run_id": run.run_id}
        if run.idea_id:
            result.update({"idea_id": run.idea_id, "version": run.version})
        return result

    @app.get("/run/{run_id}")
    async def get_run(run_id: Identifier, user_id: Identifier, request: Request):
        run = await runner(request).owned(run_id, user_id)
        return run.public()

    @app.get("/run/{run_id}/events")
    async def events(run_id: Identifier, user_id: Identifier, request: Request, last_event_id: Annotated[str | None, Header()] = None):
        work = runner(request)
        await work.owned(run_id, user_id)
        if last_event_id and (len(last_event_id) > 18 or not last_event_id.isascii() or not last_event_id.isdecimal()):
            raise BackendError(422, "VALIDATION_ERROR", "Last-Event-ID must be numeric")

        async def stream() -> AsyncIterator[str]:
            cursor = int(last_event_id or 0)
            heartbeat = time.monotonic()
            while not await request.is_disconnected():
                run = await work.store.load(run_id)
                if run is None:
                    yield 'event: error\ndata: {"code":"RUN_EXPIRED","message":"Run expired"}\n\n'
                    return
                for event in run.events:
                    if event["id"] > cursor:
                        cursor = event["id"]
                        payload = json.dumps(event["data"], ensure_ascii=False, separators=(",", ":"))
                        yield f"id: {cursor}\nevent: {event['event']}\ndata: {payload}\n\n"
                        heartbeat = time.monotonic()
                if run.phase in TERMINAL and run.events[-1]["event"] == "run_finished":
                    return
                if time.monotonic() - heartbeat >= 15:
                    yield ": ping\n\n"
                    heartbeat = time.monotonic()
                await asyncio.sleep(0.25)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Run-Id": run_id})

    @app.post("/run/{run_id}/answer")
    async def answer(run_id: Identifier, user_id: Identifier, body: Answer, request: Request):
        work = runner(request)
        async with work.store.lock(run_id):
            run = await work.owned(run_id, user_id)
            if not run.pending_question or run.pending_question["question_id"] != body.question_id or run.phase != "awaiting_answer":
                raise BackendError(409, "CONFLICT", "The question is no longer pending")
            run.context["idea"]["customer"] = (await work.guard(run, body.answer))[:200]
            run.pending_question = None
            await work.move(run, "answer")
            work.schedule(run)
        return {"status": run.status}

    @app.post("/run/{run_id}/approve")
    async def approve(run_id: Identifier, user_id: Identifier, body: Decision, request: Request):
        work = runner(request)
        async with work.store.lock(run_id):
            run = await work.owned(run_id, user_id)
            approval = run.pending_approval
            if not approval or approval["approval_id"] != body.approval_id or run.phase != "awaiting_approval":
                raise BackendError(409, "CONFLICT", "The approval is no longer pending")
            await work.backends.call("persistence", "PUT", "/approvals", run_id=run.run_id, body={
                "run_id": run.run_id, "action": approval["action"], "decision": body.decision, "cost_usd": approval["estimated_cost_usd"],
            })
            run.pending_approval = None
            run.context["deep_search"] = body.decision
            await work.move(run, "approve" if body.decision == "approved" else "decline")
            work.schedule(run)
        return {"status": run.status}

    @app.post("/ideas/{idea_id}/challenge")
    async def challenge(idea_id: Identifier, user_id: Identifier, body: Challenge, request: Request):
        work = runner(request)
        async with work.store.lock(f"challenge:{idea_id}"):
            return await work.challenge(user_id, idea_id, body.model_dump(mode="json"))

    return app


app = create_app()
