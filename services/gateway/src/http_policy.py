import re
from collections import Counter
from time import perf_counter
from uuid import uuid4

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .clients import REQUEST_ID, GatewayError

BODY_LIMIT = 64 * 1024
BUCKETS = (0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10)


def error(failure: GatewayError) -> JSONResponse:
    return JSONResponse({
        "error": {"code": failure.code, "message": str(failure), "request_id": REQUEST_ID.get(), "details": failure.details},
    }, status_code=failure.status, headers=failure.headers)


class Metrics:
    def __init__(self) -> None:
        self.requests: Counter[tuple[str, int]] = Counter()
        self.buckets: Counter[float] = Counter()
        self.total_seconds = 0.0

    def record(self, route: str, status: int, elapsed: float) -> None:
        self.requests[(route, status)] += 1
        self.total_seconds += elapsed
        for bucket in BUCKETS:
            if elapsed <= bucket:
                self.buckets[bucket] += 1

    def render(self) -> str:
        count = self.requests.total()
        return "\n".join([
            "# TYPE http_requests_total counter",
            *(f'http_requests_total{{service="gateway",route="{route}",status="{status}"}} {n}'
              for (route, status), n in sorted(self.requests.items())),
            "# TYPE http_request_duration_seconds histogram",
            *(f'http_request_duration_seconds_bucket{{le="{bound}"}} {self.buckets[bound]}' for bound in BUCKETS),
            f'http_request_duration_seconds_bucket{{le="+Inf"}} {count}',
            f"http_request_duration_seconds_count {count}",
            f"http_request_duration_seconds_sum {self.total_seconds}",
        ]) + "\n"


class HttpPolicy:
    def __init__(self, app: ASGIApp, metrics: Metrics):
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = dict(scope["headers"]).get(b"x-request-id", b"")
        request_id = incoming.decode() if re.fullmatch(rb"[A-Za-z0-9_-]{1,100}", incoming) else f"req_{uuid4().hex}"
        marker = REQUEST_ID.set(request_id)
        started = perf_counter()

        async def record(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), (b"x-request-id", request_id.encode())]
                route = getattr(scope.get("route"), "path", "unmatched")
                self.metrics.record(route, message["status"], perf_counter() - started)
            await send(message)

        try:
            if scope["method"] not in {"POST", "PUT", "PATCH"}:
                await self.app(scope, receive, record)
                return
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > BODY_LIMIT:
                    failure = GatewayError(413, "BODY_TOO_LARGE", "Request body cannot exceed 64 KiB")
                    await error(failure)(scope, receive, record)
                    return
                body.extend(chunk)
                if not message.get("more_body", False):
                    break

            body_sent = False

            async def replay() -> Message:
                nonlocal body_sent
                if body_sent:
                    return await receive()
                body_sent = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}

            await self.app(scope, replay, record)
        finally:
            REQUEST_ID.reset(marker)
