"""Polite HTTP seam for the ingestion fetchers.

In the cluster only M5 (services/tools) may reach the internet (NetworkPolicy). This module is the single seam where a fetch is made, so
the daily CronJob swaps `http_get` for an M5 call. For the one-off snapshot build it fetches directly from the PUBLIC, documented APIs
of Hacker News (Algolia), GitHub (REST search, unauthenticated) and DEV (Forem API): no login, no HTML scraping, an identifiable
User-Agent and rate limiting. Raw responses stay in `output/raw/` (git-ignored); the committed snapshot holds cleaned text only.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "idea-validator-student-project/0.1 (CS4032 coursework; polite, rate-limited)"
MAX_RATE_LIMIT_WAIT = 120


def http_get(url: str, params: dict[str, Any] | None = None, *, retries: int = 4, timeout: int = 30) -> bytes | None:
    """GET with retries/backoff; honours GitHub's rate-limit headers. Returns None when the resource is gone or keeps failing."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    tools = os.environ.get("TOOLS_URL", "")
    if tools:
        return fetch_via_tools(tools, url, retries=retries, timeout=timeout)
    for attempt in range(retries):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https API hosts)
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (404, 410, 451):
                return None
            if exc.code in (403, 429):
                reset = exc.headers.get("x-ratelimit-reset")
                wait = (
                    min(MAX_RATE_LIMIT_WAIT, max(5, int(reset) - int(time.time()) + 2)) if reset and reset.isdigit() else 30 * (attempt + 1)
                )
                time.sleep(wait)
                continue
            time.sleep(2**attempt)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(2**attempt)
    return None


def fetch_via_tools(tools_url: str, url: str, *, retries: int = 4, timeout: int = 30) -> bytes | None:
    """M5 `POST /fetch` (harness/04): the only internet path in the cluster. Returns the sanitised text, or None when M5 refuses
    (domain or robots 403, page budget 402) or keeps failing. A rate limit (429) is retried."""
    body = {"url": url, "source": urllib.parse.urlsplit(url).hostname or "", "run_id": os.environ.get("RUN_ID", "ingestion")}
    request = urllib.request.Request(
        f"{tools_url.rstrip('/')}/fetch", data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"}
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (in-cluster service URL from env)
                text = json.loads(response.read()).get("text") or ""
                return text.encode("utf-8") or None
        except urllib.error.HTTPError as exc:
            if exc.code in (402, 403, 404):
                return None
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError):
            pass
        time.sleep(2**attempt)
    return None


def get_json(url: str, params: dict[str, Any] | None = None, *, delay: float = 0.0, **kwargs: Any) -> Any | None:
    if delay:
        time.sleep(delay)
    body = http_get(url, params, **kwargs)
    if body is None:
        return None
    try:
        return json.loads(body)
    except ValueError:
        return None


def get_text(url: str, *, delay: float = 0.0, max_bytes: int = 200_000) -> str | None:
    if delay:
        time.sleep(delay)
    body = http_get(url)
    return None if body is None else body[:max_bytes].decode("utf-8", errors="replace")
