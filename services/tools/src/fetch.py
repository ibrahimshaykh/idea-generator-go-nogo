import asyncio
import hashlib
import ipaddress
import json
import os
import re
import socket
from collections import Counter
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx

from .sanitise import sanitise
from .storage import ToolStorage

MAX_BODY = 1024 * 1024
OFFICIAL = {
    "hackernews": "hacker-news.firebaseio.com", "hn": "hacker-news.firebaseio.com", "github": "api.github.com",
    "reddit": "oauth.reddit.com",
}
INGESTION_HOSTS = {"api.github.com", "dev.to", "hn.algolia.com", "raw.githubusercontent.com"}
PATHS = {
    "hacker-news.firebaseio.com": r"/v0/(?:item/[0-9]+|topstories|showstories|askstories|newstories)\.json",
    "api.github.com": r"/search/(?:repositories|issues)",
    "dev.to": r"/api/articles(?:/[0-9]+)?",
    "hn.algolia.com": r"/api/v1/search",
    "raw.githubusercontent.com": r"/[a-z0-9-]+/(?!\.{1,2}/)[a-z0-9_.-]+/HEAD/README\.md",
    "oauth.reddit.com": r"/r/(?:SideProject|startups|EntrepreneurRideAlong)/(?:search|new|hot)\.json",
}


class FetchError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after


@dataclass
class Download:
    status: int
    text: str
    content_type: str
    location: str | None
    retry_after: int | None


class ToolFetch:
    def __init__(self, storage: ToolStorage, allowlist: dict, policy: dict, transport: httpx.AsyncBaseTransport | None = None):
        self.store = storage
        self.domains = allowlist["domains"]
        self.user_agent = allowlist["user_agent"]
        self.policy = policy
        self.mock_transport = transport is not None
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(10, connect=3), follow_redirects=False, trust_env=False, transport=transport,
        )
        self.hits: Counter[str] = Counter()
        self.misses: Counter[str] = Counter()
        self.blocked: Counter[str] = Counter()

    async def close(self) -> None:
        await self.client.aclose()

    def allowed(self, url: str, source: str) -> tuple[str, str]:
        try:
            parts = urlsplit(url)
            host = parts.hostname
            valid = parts.scheme == "https" and parts.port in (None, 443) and parts.username is None and parts.password is None
        except ValueError:
            valid, host = False, None
        matches_connector = source == "web" or OFFICIAL.get(source) == host or (source == host and host in INGESTION_HOSTS)
        if not valid or not host or host not in self.domains or not matches_connector:
            raise FetchError(403, "DOMAIN_NOT_ALLOWED", "URL is outside the HTTPS connector allow-list")
        if host in PATHS and not re.fullmatch(PATHS[host], parts.path, re.I):
            raise FetchError(403, "DOMAIN_NOT_ALLOWED", "URL path is outside the public connector")
        return urlunsplit(("https", host, parts.path or "/", parts.query, "")), host

    async def check_dns(self, host: str) -> None:
        if self.mock_transport:
            return
        try:
            addresses = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM), timeout=3)
        except (TimeoutError, OSError) as exc:
            raise FetchError(502, "UPSTREAM_ERROR", "The source hostname could not be resolved") from exc
        if not addresses or any(not ipaddress.ip_address(address[4][0]).is_global for address in addresses):
            raise FetchError(403, "DOMAIN_NOT_ALLOWED", "The hostname did not resolve to public addresses")

    async def throttled(self, host: str) -> None:
        delay = await self.store.take(host, self.domains[host]["rate_per_min"])
        if not delay:
            return
        if delay <= 5:
            await asyncio.sleep(delay)
            delay = await self.store.take(host, self.domains[host]["rate_per_min"])
            if not delay:
                return
        raise FetchError(429, "RATE_LIMITED", "Domain request limit reached", delay)

    async def download(self, url: str, host: str, *, robots: bool = False) -> Download:
        await self.check_dns(host)
        await self.throttled(host)
        headers = {"User-Agent": self.user_agent, "Accept": "application/json, text/plain, text/html"}
        if host == OFFICIAL["reddit"] and not robots:
            token = os.getenv("REDDIT_ACCESS_TOKEN")
            if not token and not self.mock_transport:
                raise FetchError(503, "NOT_READY", "Reddit requires an approved API access token")
            if token:
                headers["Authorization"] = f"Bearer {token}"
        try:
            async with asyncio.timeout(10), self.client.stream("GET", url, headers=headers) as response:
                raw = bytearray()
                content_type = response.headers.get("content-type", "").split(";")[0].lower()
                if response.is_success:
                    if content_type and not (content_type.startswith("text/") or content_type.endswith(("json", "+xml"))):
                        raise FetchError(415, "UNSUPPORTED_CONTENT", "Source returned unsupported content")
                    async for chunk in response.aiter_bytes():
                        if len(raw) + len(chunk) > MAX_BODY:
                            raise FetchError(413, "RESPONSE_TOO_LARGE", "Source exceeded the 1 MiB content limit")
                        raw.extend(chunk)
                wait = response.headers.get("retry-after", "")
                return Download(
                    response.status_code, raw.decode(response.encoding or "utf-8", errors="replace"), content_type,
                    response.headers.get("location"), int(wait) if wait.isascii() and wait.isdecimal() and len(wait) < 8 else None,
                )
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise FetchError(504, "UPSTREAM_TIMEOUT", "The source timed out") from exc
        except (httpx.RequestError, LookupError) as exc:
            raise FetchError(502, "UPSTREAM_ERROR", "The source returned no valid response") from exc

    async def robots(self, url: str, host: str) -> str:
        if self.domains[host].get("robots") == "not_applicable_official_api":
            return "n/a"
        key = f"v1:fetch:robots:{host}"
        rules = await self.store.get(key)
        if rules is None:
            response = await self.download(f"https://{host}/robots.txt", host, robots=True)
            if response.status in {401, 403}:
                rules = "User-agent: *\nDisallow: /"
            elif response.status == 404:
                rules = "User-agent: *\nAllow: /"
            elif response.status == 200:
                rules = response.text
            else:
                raise FetchError(502, "ROBOTS_UNAVAILABLE", "The source robots policy could not be checked")
            await self.store.put(key, rules, 86400)
        parser = RobotFileParser()
        parser.parse(rules.splitlines())
        if not parser.can_fetch(self.user_agent.split("/")[0], url):
            raise FetchError(403, "ROBOTS_DISALLOWED", "The source robots policy disallows this path")
        return "allowed"

    async def fetch(self, requested: str, source: str, run_id: str) -> dict:
        url, host = self.allowed(requested, source)
        key = "v1:fetch:" + hashlib.sha256(url.encode()).hexdigest()[:16]
        cached = await self.store.get(key)
        if cached is not None:
            self.hits["fetch"] += 1
            return {**json.loads(cached), "from_cache": True}
        self.misses["fetch"] += 1
        attempts = 1 + max(0, min(2, self.policy.get("retries", {}).get("max", 2)))
        for attempt in range(attempts):
            robots = await self.robots(url, host)
            if cap := await self.store.page(run_id, self.policy):
                raise FetchError(402, "BUDGET_EXCEEDED", f"Run reached its {cap} cap")
            try:
                response = await self.download(url, host)
            except FetchError as exc:
                if exc.status not in {502, 504} or attempt + 1 == attempts:
                    raise
                await asyncio.sleep(0.5 * 2**attempt)
                continue
            if 200 <= response.status < 300:
                try:
                    safe, report = sanitise(response.text, json_document=response.content_type.endswith("json"))
                except ValueError as exc:
                    raise FetchError(502, "UPSTREAM_ERROR", "The source returned malformed JSON") from exc
                self.blocked.update(report["rules"])
                result = {"url": url, "status": response.status, "from_cache": False, "text": safe, "sanitiser": report, "robots": robots}
                await self.store.put(key, json.dumps(result), 86400)
                return result
            if response.location and 300 <= response.status < 400:
                url, host = self.allowed(urljoin(url, response.location), source)
                continue
            if response.status == 429 and (response.retry_after or 0) > 5:
                raise FetchError(429, "RATE_LIMITED", "The source asked for a longer cooldown", response.retry_after)
            if response.status == 429 or response.status >= 500:
                if attempt + 1 < attempts:
                    await asyncio.sleep(response.retry_after or 0.5 * 2**attempt)
                    continue
            code, status = ("RATE_LIMITED", 429) if response.status == 429 else ("UPSTREAM_ERROR", 502)
            raise FetchError(status, code, f"Source returned HTTP {response.status}", response.retry_after)
        raise FetchError(502, "UPSTREAM_ERROR", "The source did not return a usable response")
