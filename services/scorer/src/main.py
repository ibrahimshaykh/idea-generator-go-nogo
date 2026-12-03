"""M10 scoring model server (port 8023): POST /score, GET /health, GET /ready, GET /metrics.

It scores ONE dimension of an idea and returns DimensionScore-shaped JSON. It never decides or mentions a verdict (M11 does that,
deterministically).

Backend (env SCORER_BACKEND): `rules` (default: deterministic rubric baseline, no model needed) or `model` (the fine-tuned model
from MODEL_PATH, retry once, then the hosted model from HOSTED_MODEL_NAME + HOSTED_API_KEY, then abstain). Every fallback is
logged and counted."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, cast

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import legacy_bridge
from .backends import HostedBackend, LocalBackend, Scorer
from .prompt import DIMENSIONS

SERVICE = "scorer"
log = logging.getLogger("scorer")


class EvidenceIn(BaseModel):
    model_config = ConfigDict(extra="allow")
    evidence_id: str = Field(pattern=r"^card_[0-9a-f]{4,64}#c\d+$")
    card_id: str = ""
    quote: str = Field(min_length=1)


class ScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rubric: str = Field(pattern=r"^[a-z_]+@v\d+$")
    idea: str | dict[str, Any]
    evidence: list[EvidenceIn] = Field(default_factory=list)
    profile: dict[str, Any] | None = None
    features: dict[str, Any] | None = None
    run_id: str = ""


def build_scorer() -> Scorer:
    mode = os.environ.get("SCORER_BACKEND", "rules")
    if mode != "model":
        return Scorer("rules")
    local = LocalBackend(os.environ["MODEL_PATH"]) if os.environ.get("MODEL_PATH") else None
    key, name = os.environ.get("HOSTED_API_KEY", ""), os.environ.get("HOSTED_MODEL_NAME", "")
    hosted = HostedBackend(name, key) if key and name else None
    return Scorer("model", local, hosted, lambda event: log.warning(json.dumps(event, sort_keys=True)))


def idea_text(idea: str | dict[str, Any]) -> str:
    if isinstance(idea, str):
        return idea
    return " ".join(str(idea[k]) for k in ("title", "text") if idea.get(k)) or json.dumps(idea, sort_keys=True)


def create_app(scorer: Scorer | None = None) -> FastAPI:
    app = FastAPI(title=SERVICE)
    state: dict[str, Any] = {"scorer": scorer, "requests": 0}

    def get_scorer() -> Scorer:
        if state["scorer"] is None:
            state["scorer"] = build_scorer()
        return cast(Scorer, state["scorer"])

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        body = {"error": {"code": "VALIDATION_ERROR", "message": "invalid request", "request_id": "", "details": {"errors": errors}}}
        return JSONResponse(status_code=422, content=body)

    @app.exception_handler(ValidationError)
    async def invalid_body(request: Request, exc: ValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        body = {"error": {"code": "VALIDATION_ERROR", "message": "invalid request", "request_id": "", "details": {"errors": errors}}}
        return JSONResponse(status_code=422, content=body)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        body = {"error": {"code": "VALIDATION_ERROR", "message": str(exc.detail), "request_id": "", "details": {}}}
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> JSONResponse:
        scorer_ = get_scorer()
        if scorer_.mode == "rules":
            return JSONResponse({"ready": True, "backend": "rules@v1"})
        local_ok = scorer_.local is not None and getattr(scorer_.local, "loaded", False)
        hosted_ok = scorer_.hosted is not None
        ok = local_ok or hosted_ok  # ready only when at least one model can answer
        return JSONResponse({"ready": ok, "local_loaded": local_ok, "hosted_configured": hosted_ok}, status_code=200 if ok else 503)

    @app.post("/score")
    async def score(request: Request) -> dict[str, Any]:
        state["requests"] += 1
        raw = await request.json()
        if isinstance(raw, dict) and legacy_bridge.is_legacy(raw):
            if raw["dimension"] not in DIMENSIONS:
                raise HTTPException(status_code=422, detail=f"unknown dimension {raw['dimension']}")
            return legacy_bridge.answer(raw)
        body = ScoreRequest.model_validate(raw)
        dimension = body.rubric.split("@")[0]
        if dimension not in DIMENSIONS:
            raise HTTPException(status_code=422, detail=f"unknown dimension {dimension}")
        evidence = [item.model_dump() for item in body.evidence]
        return get_scorer().score(dimension, body.rubric, idea_text(body.idea), evidence, body.features)

    @app.get("/metrics")
    def metrics() -> PlainTextResponse:
        counters = get_scorer().metrics
        lines = [f'http_requests_total{{service="{SERVICE}",route="/score"}} {state["requests"]}']
        lines += [f"{name} {value}" for name, value in sorted(counters.items())]
        return PlainTextResponse("\n".join(lines) + "\n")

    return app


app = create_app()
