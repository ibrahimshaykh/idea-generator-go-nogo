"""M9 validation agents service (port 8022): POST /validate-idea, POST /score-one, GET /health, GET /ready.

`/validate-idea` runs the four scorers in parallel and returns six DimensionScores, the gate inputs M11 consumes, and the computed
features. It never produces a verdict. `/score-one` re-runs a single dimension (the what-if path, harness/07)."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any, cast

import yaml
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from schemas.models import Dimension, DimensionScore, StudentProfile

from .agents import DIMENSIONS, Deps, validate_idea
from .clients import HttpKB, HttpScorer

SERVICE = "validators"


class IdeaIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    text: str = Field(default="", max_length=3000)
    core_features: list[str] = Field(default_factory=list, max_length=30)
    customer: str = Field(default="", max_length=200)
    niche: str = ""
    named_competitors: list[str] = Field(default_factory=list, max_length=20)


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idea: IdeaIn
    profile: StudentProfile
    evidence: list[dict[str, Any]] | None = None
    run_id: str = ""


class ScoreOneRequest(ValidateRequest):
    dimension: Dimension


def load_rubric_versions(path: Path) -> dict[str, int]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    versions = {str(k): int(v) for k, v in data["dimensions"].items()}
    missing = set(DIMENSIONS) - set(versions)
    if missing:
        raise ValueError(f"rubric_versions.yaml lacks {sorted(missing)}")
    return versions


def build_deps() -> Deps:
    versions = load_rubric_versions(Path(os.environ.get("RUBRIC_VERSIONS_FILE", "config/rubric_versions.yaml")))
    return Deps(HttpKB(os.environ["KB_URL"]), HttpScorer(os.environ["SCORER_URL"]), versions, date.today)


def create_app(deps: Deps | None = None) -> FastAPI:
    app = FastAPI(title=SERVICE)
    state: dict[str, Any] = {"deps": deps}

    def get_deps() -> Deps:
        if state["deps"] is None:
            state["deps"] = build_deps()
        return cast(Deps, state["deps"])

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        body = {"error": {"code": "VALIDATION_ERROR", "message": "invalid request", "request_id": "", "details": {"errors": errors}}}
        return JSONResponse(status_code=422, content=body)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": SERVICE}

    @app.get("/ready")
    async def ready() -> JSONResponse:
        try:
            d = get_deps()
        except (KeyError, OSError, ValueError) as exc:
            return JSONResponse({"ready": False, "error": f"configuration: {type(exc).__name__}"}, status_code=503)
        kb_ok = await d.kb.ready() if hasattr(d.kb, "ready") else True
        scorer_ok = await d.scorer.ready() if hasattr(d.scorer, "ready") else True
        ok = kb_ok and scorer_ok
        return JSONResponse({"ready": ok, "kb": kb_ok, "scorer": scorer_ok}, status_code=200 if ok else 503)

    def package(result: dict[str, Any]) -> dict[str, Any]:
        for score in result["scores"]:
            DimensionScore.model_validate(score)  # the response must satisfy the frozen contract
        return result

    @app.post("/validate-idea")
    async def validate(body: ValidateRequest) -> dict[str, Any]:
        result = await validate_idea(get_deps(), body.idea.model_dump(), body.profile.model_dump(), body.run_id, body.evidence)
        return package(result)

    @app.post("/score-one")
    async def score_one(body: ScoreOneRequest) -> dict[str, Any]:
        result = await validate_idea(
            get_deps(), body.idea.model_dump(), body.profile.model_dump(), body.run_id, body.evidence, body.dimension.value
        )
        return package(result)

    return app


app = create_app()
