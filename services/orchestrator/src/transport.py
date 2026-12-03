import asyncio
import os
import random
from collections.abc import Awaitable, Callable
from typing import Any

import httpx


class BackendError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code


class Backends:
    def __init__(
        self, urls: dict[str, str], timeouts: dict[str, float], retries: int,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.urls = urls
        self.timeouts = timeouts
        self.retries = max(0, min(2, retries))
        self.client = httpx.AsyncClient(transport=transport, trust_env=False, follow_redirects=False)

    @classmethod
    def from_env(cls, policy: dict) -> "Backends":
        services = ("persistence", "kb", "validators", "verdict", "analyst", "ideation", "critic", "scouts", "agentops")
        urls = {name: os.environ[f"{name.upper()}_URL"] for name in services if os.getenv(f"{name.upper()}_URL")}
        return cls(urls, policy["timeouts_s"], policy["retries"]["max"])

    async def close(self) -> None:
        await self.client.aclose()

    async def call(
        self, service: str, method: str, path: str, *, run_id: str = "", body: dict | None = None,
        params: dict | None = None, retry: bool = False, on_retry: Callable[[int, str], Awaitable[None]] | None = None,
    ) -> Any:
        url = self.urls.get(service)
        if not url:
            raise BackendError(503, "NOT_READY", f"{service} is unavailable")
        profile = "agent" if service in {"validators", "ideation"} else "tool"
        timeout = self.timeouts[profile]
        attempts = 1 + (self.retries if retry else 0)
        for attempt in range(attempts):
            try:
                response = await self.client.request(
                    method, url.rstrip("/") + path, json=body, params=params,
                    headers={"X-Run-Id": run_id} if run_id else {}, timeout=httpx.Timeout(timeout, connect=min(3, timeout)),
                )
                if response.is_success:
                    return response.json() if response.content else {}
                code, message = "UPSTREAM_ERROR", f"{service} rejected the request"
                try:
                    error = response.json()["error"]
                    code, message = error["code"], error["message"]
                except (KeyError, ValueError, TypeError):
                    pass
                failure = BackendError(response.status_code, code, message)
            except httpx.TimeoutException:
                failure = BackendError(504, "UPSTREAM_TIMEOUT", f"{service} timed out")
            except (httpx.RequestError, ValueError):
                failure = BackendError(502, "UPSTREAM_ERROR", f"{service} returned no valid response")
            if failure.status not in {502, 503, 504} or attempt + 1 == attempts:
                raise failure
            if on_retry is not None:
                await on_retry(attempt + 1, failure.code)
            await asyncio.sleep(0.5 * 2**attempt + random.uniform(0, 0.1))
        raise RuntimeError("Unreachable retry state")
