import asyncio
import os
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from uuid import uuid4

import anyio
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import ValidationError
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from schemas.models import DIMENSIONS, StudentProfile

from .clients import Backends, GatewayError
from .http_policy import HttpPolicy, Metrics, error
from .limits import RedisLimits
from .models import Answer, Approval, Challenge, Credentials, Discover, Identifier, Validate, WhatIf

HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)


class Gateway:
    def __init__(self, backends: Backends, limits: RedisLimits, secret: str, dummy_hash: str):
        self.backends = backends
        self.limits = limits
        self.secret = secret
        self.dummy_hash = dummy_hash

    async def require_credit(self, scope: str, subject: str, capacity: int) -> None:
        wait = await self.limits.take(scope, subject, capacity)
        if wait:
            raise GatewayError(429, "RATE_LIMITED", "Too many requests", headers={"Retry-After": str(wait)})

    def token(self, user_id: str) -> dict[str, str]:
        now = datetime.now(UTC)
        token = jwt.encode({"sub": user_id, "iat": now, "exp": now + timedelta(hours=1)}, self.secret, algorithm="HS256")
        return {"user_id": user_id, "token": token}

    async def start(self, user_id: str, kind: str, payload: dict, response: Response) -> dict:
        result = await self.backends.call("orchestrator", "POST", "/run", body={"kind": kind, "payload": payload, "user_id": user_id})
        response.headers["X-Run-Id"] = result["run_id"]
        return result

    async def run_call(self, run_id: str, user: str, method: str, suffix: str = "", body: dict | None = None):
        return await self.backends.call(
            "orchestrator", method, f"/run/{run_id}{suffix}", run_id=run_id, params={"user_id": user}, body=body,
        )


def runtime(request: Request) -> Gateway:
    return request.app.state.gateway


def unauthenticated() -> GatewayError:
    return GatewayError(401, "UNAUTHENTICATED", "Valid credentials required", headers={"WWW-Authenticate": "Bearer"})


async def current_user(request: Request, authorization: Annotated[str | None, Header()] = None) -> str:
    gateway = runtime(request)
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise unauthenticated()
    try:
        claims = jwt.decode(token, gateway.secret, algorithms=["HS256"], options={"require": ["exp", "iat", "sub"]})
    except jwt.InvalidTokenError as exc:
        raise unauthenticated() from exc
    user = claims["sub"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", user):
        raise unauthenticated()
    if request.method == "GET":
        await gateway.require_credit("read", user, 120)
    return user


User = Annotated[str, Depends(current_user)]
Runtime = Annotated[Gateway, Depends(runtime)]


def create_app(backends: Backends | None = None, limits: RedisLimits | None = None, secret: str | None = None) -> FastAPI:
    metrics = Metrics()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        signing_key = secret if secret is not None else os.environ["JWT_SECRET"]
        if len(signing_key.encode()) < 32:
            raise RuntimeError("JWT_SECRET must contain at least 32 bytes")
        services = backends or Backends(os.environ["PERSISTENCE_URL"], os.environ["ORCHESTRATOR_URL"])
        redis = limits or RedisLimits(os.environ["REDIS_URL"])
        application.state.gateway = Gateway(services, redis, signing_key, await run_in_threadpool(HASHER.hash, uuid4().hex))
        try:
            yield
        finally:
            await services.close()
            if limits is None:
                await redis.close()

    app = FastAPI(title="gateway", lifespan=lifespan)
    app.add_middleware(HttpPolicy, metrics=metrics)

    @app.exception_handler(GatewayError)
    async def gateway_error(request: Request, exc: GatewayError):
        return error(exc)

    @app.exception_handler(ValidationError)
    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError | ValidationError):
        fields = [{"field": ".".join(map(str, item["loc"])), "message": item["msg"]} for item in exc.errors()]
        return error(GatewayError(422, "VALIDATION_ERROR", "Request validation failed", {"fields": fields}))

    @app.exception_handler(RedisError)
    async def redis_error(request: Request, exc: RedisError):
        return error(GatewayError(503, "NOT_READY", "Rate-limit storage unavailable"))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        code = "NOT_FOUND" if exc.status_code == 404 else "BAD_REQUEST"
        return error(GatewayError(exc.status_code, code, str(exc.detail), headers=exc.headers))

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "gateway"}

    @app.get("/ready")
    async def ready(gateway: Runtime):
        checks = await asyncio.gather(
            gateway.backends.call("orchestrator", "GET", "/ready"),
            gateway.backends.call("persistence", "GET", "/ready"),
            gateway.limits.ping(), return_exceptions=True,
        )
        failing = [
            name for name, result in zip(("orchestrator", "persistence", "redis"), checks)
            if isinstance(result, BaseException) or result is False
        ]
        if failing:
            raise GatewayError(503, "NOT_READY", "A required service is unavailable", {"failing": failing})
        return {"ready": True}

    @app.post("/auth/register", status_code=201)
    async def register(body: Credentials, request: Request, gateway: Runtime):
        await gateway.require_credit("auth", request.client.host if request.client else "unknown", 10)
        hashed = await run_in_threadpool(HASHER.hash, body.password.get_secret_value())
        user = await gateway.backends.call("persistence", "POST", "/users", body={"email": body.email.lower(), "password_hash": hashed})
        return gateway.token(user["user_id"])

    @app.post("/auth/login")
    async def login(body: Credentials, request: Request, gateway: Runtime):
        await gateway.require_credit("auth", request.client.host if request.client else "unknown", 10)
        try:
            user = await gateway.backends.call("persistence", "GET", "/users", params={"email": body.email.lower()})
        except GatewayError as exc:
            if exc.status != 404:
                raise
            user = None
        hashed = user["password_hash"] if user is not None else gateway.dummy_hash
        try:
            await run_in_threadpool(HASHER.verify, hashed, body.password.get_secret_value())
        except (InvalidHashError, VerificationError) as exc:
            raise unauthenticated() from exc
        if user is None:
            raise unauthenticated()
        return gateway.token(user["user_id"])

    @app.get("/profile")
    async def profile(user: User, gateway: Runtime):
        return await gateway.backends.call("persistence", "GET", f"/profiles/{user}")

    @app.put("/profile")
    async def save_profile(body: dict[str, Any], user: User, gateway: Runtime):
        if "user_id" in body:
            raise GatewayError(422, "VALIDATION_ERROR", "user_id is set by the gateway")
        profile = StudentProfile.model_validate({**body, "user_id": user})
        return await gateway.backends.call("persistence", "PUT", f"/profiles/{user}", body=profile.model_dump(mode="json"))

    @app.post("/discover", status_code=202)
    async def discover(body: Discover, user: User, gateway: Runtime, response: Response):
        await gateway.require_credit("discover", user, 5)
        return await gateway.start(user, "discover", body.model_dump(exclude_none=True), response)

    @app.post("/validate", status_code=202)
    async def validate(body: Validate, user: User, gateway: Runtime, response: Response):
        await gateway.require_credit("validate", user, 10)
        return await gateway.start(user, "validate", body.model_dump(exclude_none=True), response)

    @app.get("/runs/{run_id}")
    async def run_status(run_id: Identifier, user: User, gateway: Runtime, response: Response):
        response.headers["X-Run-Id"] = run_id
        return await gateway.run_call(run_id, user, "GET")

    @app.get("/runs/{run_id}/events")
    async def events(run_id: Identifier, user: User, gateway: Runtime, last_event_id: Annotated[str | None, Header()] = None):
        if last_event_id and not re.fullmatch(r"[0-9]{1,18}", last_event_id):
            raise GatewayError(422, "VALIDATION_ERROR", "Last-Event-ID must be a numeric step ID")
        lease = uuid4().hex
        if not await gateway.limits.acquire_stream(user, lease):
            raise GatewayError(429, "RATE_LIMITED", "Too many event streams", headers={"Retry-After": "15"})
        try:
            stream = await gateway.backends.events(run_id, user, last_event_id or None)
        except BaseException:
            with anyio.CancelScope(shield=True), suppress(RedisError):
                await gateway.limits.release_stream(user, lease)
            raise

        async def relay() -> AsyncIterator[bytes]:
            try:
                async for chunk in stream.aiter_bytes():
                    if not await gateway.limits.renew_stream(user, lease):
                        break
                    yield chunk
            finally:
                with anyio.CancelScope(shield=True):
                    await stream.aclose()
                    with suppress(RedisError):
                        await gateway.limits.release_stream(user, lease)

        return StreamingResponse(relay(), media_type="text/event-stream", headers={
            "X-Run-Id": run_id, "X-Accel-Buffering": "no", "Cache-Control": "no-cache",
        })

    @app.post("/runs/{run_id}/answer")
    async def answer(run_id: Identifier, body: Answer, user: User, gateway: Runtime, response: Response):
        response.headers["X-Run-Id"] = run_id
        return await gateway.run_call(run_id, user, "POST", "/answer", body.model_dump())

    @app.post("/runs/{run_id}/approve")
    async def approve(run_id: Identifier, body: Approval, user: User, gateway: Runtime, response: Response):
        response.headers["X-Run-Id"] = run_id
        return await gateway.run_call(run_id, user, "POST", "/approve", body.model_dump())

    @app.post("/ideas/{idea_id}/challenge")
    async def challenge(idea_id: Identifier, body: Challenge, user: User, gateway: Runtime):
        return await gateway.backends.call(
            "orchestrator", "POST", f"/ideas/{idea_id}/challenge", params={"user_id": user}, body=body.model_dump(mode="json"),
        )

    @app.post("/ideas/{idea_id}/whatif")
    async def whatif(idea_id: Identifier, body: WhatIf, user: User, gateway: Runtime, response: Response):
        if body.apply is None:
            verdict = await gateway.backends.call("persistence", "GET", "/verdicts", params={"user_id": user, "idea_id": idea_id})
            return {"what_would_make_go": verdict["what_would_make_go"]}
        response.status_code = 202
        return await gateway.start(user, "whatif", {"idea_id": idea_id, **body.model_dump(mode="json", exclude_none=True)}, response)

    @app.get("/ideas")
    async def ideas(user: User, gateway: Runtime, limit: Annotated[int, Query(ge=1, le=100)] = 20, cursor: Identifier | None = None):
        params: dict = {"user_id": user, "limit": limit}
        if cursor is not None:
            params["cursor"] = cursor
        return await gateway.backends.call("persistence", "GET", "/ideas", params=params)

    @app.get("/ideas/{idea_id}/versions")
    async def versions(idea_id: Identifier, user: User, gateway: Runtime):
        return await gateway.backends.call("persistence", "GET", f"/ideas/{idea_id}/versions", params={"user_id": user})

    @app.get("/compare")
    async def compare(a: Identifier, b: Identifier, user: User, gateway: Runtime):
        left, right = await asyncio.gather(*(
            gateway.backends.call("persistence", "GET", "/verdicts", params={"user_id": user, "idea_id": idea})
            for idea in (a, b)
        ))
        left_scores = {score["dimension"]: score for score in left["scores"]}
        right_scores = {score["dimension"]: score for score in right["scores"]}
        return {
            "dimensions": [
                {"dimension": dim, "a": {key: left_scores[dim][key] for key in ("score", "confidence")},
                 "b": {key: right_scores[dim][key] for key in ("score", "confidence")}}
                for dim in DIMENSIONS
            ],
            "a_verdict": left["verdict"],
            "b_verdict": right["verdict"],
        }

    @app.get("/metrics", response_class=PlainTextResponse)
    async def prometheus():
        return PlainTextResponse(metrics.render(), media_type="text/plain; version=0.0.4")

    return app


app = create_app()
