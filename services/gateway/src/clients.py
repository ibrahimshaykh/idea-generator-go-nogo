from collections.abc import Mapping
from contextvars import ContextVar
from typing import Any, Literal

import httpx

REQUEST_ID: ContextVar[str] = ContextVar("request_id", default="")
Target = Literal["persistence", "orchestrator"]


class GatewayError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None, headers: Mapping[str, str] | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.details = details or {}
        self.headers = headers


class Backends:
    def __init__(self, persistence: str, orchestrator: str, transport: httpx.AsyncBaseTransport | None = None):
        self.urls = {"persistence": persistence, "orchestrator": orchestrator}
        self.client = httpx.AsyncClient(timeout=5, transport=transport, trust_env=False, follow_redirects=False)

    async def close(self) -> None:
        await self.client.aclose()

    @staticmethod
    def check(response: httpx.Response) -> None:
        if response.is_success:
            return
        if 400 <= response.status_code < 500:
            try:
                details = response.json()["error"]
                raise GatewayError(response.status_code, details["code"], details["message"], details.get("details"))
            except (ValueError, KeyError, TypeError):
                raise GatewayError(response.status_code, "REQUEST_REJECTED", "The service rejected the request") from None
        raise GatewayError(502, "UPSTREAM_ERROR", "A backend service failed")

    def url(self, target: Target, path: str) -> str:
        return self.urls[target].rstrip("/") + path

    @staticmethod
    def headers(run_id: str | None = None) -> dict[str, str]:
        headers = {"X-Request-Id": REQUEST_ID.get()}
        if run_id is not None:
            headers["X-Run-Id"] = run_id
        return headers

    async def call(
        self, target: Target, method: str, path: str, *, body: dict | None = None, params: dict | None = None,
        run_id: str | None = None,
    ) -> Any:
        try:
            response = await self.client.request(
                method, self.url(target, path), headers=self.headers(run_id), json=body, params=params,
                timeout=httpx.Timeout(120, connect=5) if path.endswith("/challenge") else httpx.USE_CLIENT_DEFAULT,
            )
        except httpx.TimeoutException as exc:
            raise GatewayError(504, "UPSTREAM_TIMEOUT", f"{target} timed out") from exc
        except httpx.RequestError as exc:
            raise GatewayError(502, "UPSTREAM_ERROR", f"{target} is unavailable") from exc
        self.check(response)
        try:
            return response.json()
        except ValueError as exc:
            raise GatewayError(502, "UPSTREAM_ERROR", f"{target} returned an invalid response") from exc

    async def events(self, run_id: str, user_id: str, after: str | None) -> httpx.Response:
        headers = {**self.headers(run_id), "Accept": "text/event-stream", "Accept-Encoding": "identity"}
        if after is not None:
            headers["Last-Event-ID"] = after
        request = self.client.build_request(
            "GET", self.url("orchestrator", f"/run/{run_id}/events"),
            headers=headers, params={"user_id": user_id}, timeout=httpx.Timeout(25, connect=5),
        )
        try:
            response = await self.client.send(request, stream=True)
        except httpx.TimeoutException as exc:
            raise GatewayError(504, "UPSTREAM_TIMEOUT", "The orchestrator timed out") from exc
        except httpx.RequestError as exc:
            raise GatewayError(502, "UPSTREAM_ERROR", "The orchestrator is unavailable") from exc
        if response.is_success and response.headers.get("content-type", "").startswith("text/event-stream"):
            return response
        try:
            if not response.is_success:
                await response.aread()
                self.check(response)
            raise GatewayError(502, "UPSTREAM_ERROR", "The orchestrator did not return an event stream")
        finally:
            await response.aclose()
