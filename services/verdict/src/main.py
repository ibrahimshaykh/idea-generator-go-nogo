"""M11 verdict service (port 8024): POST /verdict, POST /whatif, GET /health, GET /ready. ZERO model calls (harness/15)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from schemas.models import Dimension, DimensionScore, StudentProfile, Verdict

from . import thin_slice_compat
from .config import Config, ConfigError, config_dir, load_config
from .engine import EngineError, check_scores, evaluate, num

SERVICE = "verdict"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DuplicateProduct(_Strict):
    name: str
    card_id: str


class GateInputs(_Strict):
    n_sources: int = Field(ge=0)
    n_platforms: int = Field(ge=0)
    estimated_effort_hours: float = Field(ge=0)
    risk_blockers: list[str] = Field(default_factory=list)
    duplicate_products: list[DuplicateProduct] = Field(default_factory=list)


class Objection(_Strict):
    dimension: Dimension
    claim_id: str
    accepted: bool


class VerdictRequest(_Strict):
    """Weights are NOT part of the request: they come from the profile goal and the ConfigMap."""

    idea_id: str
    version: int = Field(ge=1)
    run_id: str
    profile: StudentProfile
    scores: list[dict[str, Any]]
    gate_inputs: GateInputs
    objections: list[Objection] = Field(default_factory=list)


class WhatIfApply(_Strict):
    dimension: Dimension
    new_score: float = Field(ge=0, le=5)


def canonical(payload: Any) -> bytes:
    """Byte-identical output: sorted keys, no whitespace, no timestamps."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _error(status: int, code: str, message: str, request_id: str = "", details: dict[str, Any] | None = None) -> Response:
    body = {"error": {"code": code, "message": message, "request_id": request_id, "details": details or {}}}
    return Response(content=canonical(body), status_code=status, media_type="application/json")


def create_app(directory: Path | None = None) -> FastAPI:
    app = FastAPI(title=SERVICE)
    loaded: dict[str, Config] = {}

    def get_config() -> Config:
        if "cfg" not in loaded:  # a failure is retried on the next call; a success is never reloaded (needs a rollout)
            loaded["cfg"] = load_config(directory or config_dir())
        return loaded["cfg"]

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    def ready() -> Response:
        try:
            cfg = get_config()
        except ConfigError as exc:
            return _error(503, "CONFIG_INVALID", str(exc))
        versions = {"rubrics": cfg.rubric_set, "profile_weights": cfg.weights_version}
        return Response(content=canonical({"ready": True, "versions": versions}), media_type="application/json")

    async def _parse(request: Request) -> tuple[dict[str, Any], str]:
        request_id = request.headers.get("x-request-id", "")
        try:
            body = json.loads(await request.body(), parse_float=Decimal)
        except (ValueError, UnicodeDecodeError) as exc:
            raise EngineError("VALIDATION_ERROR", f"body is not valid JSON: {exc}") from exc
        if not isinstance(body, dict):
            raise EngineError("VALIDATION_ERROR", "body must be a JSON object")
        return body, request_id

    def _validate(body: dict[str, Any]) -> None:
        if "weights" in body:
            raise EngineError("WEIGHTS_INVALID", "weights cannot be sent: they come from the profile goal and the ConfigMap")
        if "scores" in body and isinstance(body["scores"], list):
            check_scores(body["scores"])  # EVIDENCE_REQUIRED / DIMENSIONS_INCOMPLETE before generic validation
        try:
            VerdictRequest.model_validate(body)
            for score in body["scores"]:
                DimensionScore.model_validate(score)
        except ValidationError as exc:
            raise EngineError(
                "VALIDATION_ERROR",
                "request does not match the contract",
                details={"errors": exc.errors(include_context=False, include_url=False)},
            ) from exc

    def _run(body: dict[str, Any], apply: tuple[str, Decimal] | None = None) -> Response:
        cfg = get_config()  # an unusable ConfigMap is a 503 before anything else
        if thin_slice_compat.is_thin_slice(body):
            body = thin_slice_compat.expand(body)
        _validate(body)
        result = evaluate(body, cfg, apply)
        card = Verdict.model_validate(result).model_dump(mode="json")  # response must satisfy the frozen contract
        return Response(content=canonical(card), media_type="application/json")

    async def _handle(request: Request, what_if: bool) -> Response:
        request_id = ""
        try:
            body, request_id = await _parse(request)
            apply: tuple[str, Decimal] | None = None
            if what_if:
                try:
                    change = WhatIfApply.model_validate(body.pop("apply", None))
                except ValidationError as exc:
                    raise EngineError(
                        "VALIDATION_ERROR",
                        "'apply' must be {dimension, new_score 0-5}",
                        details={"errors": exc.errors(include_context=False, include_url=False)},
                    ) from exc
                apply = (change.dimension.value, num(change.new_score))
            return _run(body, apply)
        except EngineError as exc:
            return _error(exc.status, exc.code, exc.message, request_id, exc.details)
        except ConfigError as exc:
            return _error(503, "CONFIG_INVALID", str(exc), request_id)

    @app.post("/verdict")
    async def verdict(request: Request) -> Response:
        return await _handle(request, what_if=False)

    @app.post("/whatif")
    async def whatif(request: Request) -> Response:
        """Pure what-if: re-runs the engine with one score replaced. It never mutates state (M3 creates the new version)."""
        return await _handle(request, what_if=True)

    return app


app = create_app()
