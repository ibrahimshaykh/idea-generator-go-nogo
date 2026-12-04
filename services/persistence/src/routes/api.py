import json
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from schemas.models import StudentProfile

from ..models import Approval, CacheWrite, Email, IdeaCreate, IdeaVersionCreate, Identifier, UserCreate, VerdictWrite
from ..services.persistence import Persistence

router = APIRouter()


def service(request: Request) -> Persistence:
    return request.app.state.persistence


def error(status: int, code: str, message: str, details: dict | None = None, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "request_id": uuid4().hex, "details": details}},
        status_code=status,
        headers=headers,
    )


Store = Annotated[Persistence, Depends(service)]


@router.get("/health")
def health():
    return {"status": "ok", "service": "persistence"}


@router.get("/ready")
def readiness(store: Store):
    failing = store.failing_dependencies()
    if failing:
        return error(503, "NOT_READY", "Storage dependencies unavailable", {"failing": failing})
    return {"ready": True}


@router.post("/users", status_code=201)
def create_user(body: UserCreate, store: Store):
    return store.create_user(body)


@router.get("/users")
def user_by_email(email: Email, store: Store, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return store.user_by_email(email)


@router.get("/users/{user_id}")
def user_by_id(user_id: Identifier, store: Store):
    return store.user_by_id(user_id)


@router.get("/profiles/{user_id}")
def get_profile(user_id: Identifier, store: Store):
    return store.profile(user_id)


@router.put("/profiles/{user_id}")
def put_profile(user_id: Identifier, profile: StudentProfile, store: Store):
    return store.put_profile(user_id, profile)


@router.post("/ideas", status_code=201)
def create_idea(body: IdeaCreate, store: Store):
    return store.create_idea(body)


@router.get("/ideas")
def ideas(user_id: Identifier, store: Store, limit: Annotated[int, Query(ge=1, le=100)] = 20, cursor: Identifier | None = None):
    return store.ideas(user_id, cursor or "", limit)


@router.post("/ideas/{idea_id}/versions", status_code=201)
def add_version(idea_id: Identifier, body: IdeaVersionCreate, store: Store):
    return store.add_version(body.user_id, idea_id, body.text, reuse_unchanged=body.reuse_unchanged)


@router.get("/ideas/{idea_id}/versions")
def versions(idea_id: Identifier, user_id: Identifier, store: Store):
    return store.versions(user_id, idea_id)


@router.post("/verdicts", status_code=201)
def save_verdict(body: VerdictWrite, store: Store):
    return store.save_verdict(body)


@router.get("/verdicts")
def verdict(user_id: Identifier, idea_id: Identifier, store: Store, version: Annotated[int, Query(ge=1)] | None = None):
    return store.verdict(user_id, idea_id, version)


@router.put("/approvals")
def put_approval(body: Approval, store: Store):
    return store.put_approval(body)


@router.get("/approvals")
def approvals(run_id: Identifier, store: Store):
    return store.approvals(run_id)


@router.get("/cache/{key}")
def get_cache(key: str, store: Store):
    raw = store.get_cache(key)
    if raw is None:
        return error(404, "CACHE_MISS", "Cache entry not found", headers={"X-Cache": "MISS"})
    return JSONResponse({"value": json.loads(raw)}, headers={"X-Cache": "HIT"})


@router.put("/cache/{key}", status_code=204, response_class=Response)
def put_cache(key: str, body: CacheWrite, store: Store):
    store.put_cache(key, body)
    return Response(status_code=204)


@router.delete("/cache")
def delete_cache(prefix: str, store: Store):
    return {"deleted": store.delete_cache(prefix)}


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(store: Store):
    return PlainTextResponse(store.metrics(), media_type="text/plain; version=0.0.4")
