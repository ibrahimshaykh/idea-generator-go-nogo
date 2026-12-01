"""HTTP clients for the services M9 depends on. URLs always come from the environment (docs/SERVICE_DNS.md); nothing is hard-coded."""

from __future__ import annotations

from typing import Any, Protocol

import httpx


class UpstreamError(Exception):
    """A dependency (KB or scorer) failed; the calling scorer abstains instead of guessing."""


class KB(Protocol):
    async def search(self, query: str, k: int, run_id: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]: ...

    async def card(self, card_id: str) -> dict[str, Any] | None: ...

    async def competitors_check(self, names: list[str]) -> dict[str, Any]: ...


class Scorer(Protocol):
    async def score(self, payload: dict[str, Any]) -> dict[str, Any]: ...


class HttpKB:
    def __init__(self, base_url: str, client: httpx.AsyncClient | None = None) -> None:
        self._client = client or httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=20)

    async def search(self, query: str, k: int, run_id: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        body: dict[str, Any] = {"query": query[:1000], "k": k, "run_id": run_id}
        if filters:
            body["filters"] = filters
        try:
            response = await self._client.post("/search", json=body)
            response.raise_for_status()
            return list(response.json()["items"])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise UpstreamError(f"kb /search failed: {type(exc).__name__}") from exc

    async def card(self, card_id: str) -> dict[str, Any] | None:
        try:
            response = await self._client.get(f"/cards/{card_id}")
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return dict(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(f"kb /cards failed: {type(exc).__name__}") from exc

    async def competitors_check(self, names: list[str]) -> dict[str, Any]:
        try:
            response = await self._client.post("/competitors/check", json={"names": names})
            response.raise_for_status()
            return dict(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(f"kb /competitors/check failed: {type(exc).__name__}") from exc

    async def ready(self) -> bool:
        try:
            return (await self._client.get("/ready")).status_code == 200
        except httpx.HTTPError:
            return False


class HttpScorer:
    def __init__(self, base_url: str, client: httpx.AsyncClient | None = None) -> None:
        self._client = client or httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=60)

    async def score(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._client.post("/score", json=payload)
            response.raise_for_status()
            return dict(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            raise UpstreamError(f"scorer /score failed: {type(exc).__name__}") from exc

    async def ready(self) -> bool:
        try:
            return (await self._client.get("/ready")).status_code == 200
        except httpx.HTTPError:
            return False
