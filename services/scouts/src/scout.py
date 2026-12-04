import asyncio
import hashlib
import json
import logging
from urllib.parse import urlencode

import httpx
from redis.asyncio import Redis

from schemas.models import IdeaCard

from .parsers import github_card, hn_card, reddit_card

LOG = logging.getLogger(__name__)
SOURCES = ("hackernews", "github", "reddit")
HN = "https://hacker-news.firebaseio.com/v0"


class FetchBudgetExceeded(Exception):
    pass


class Circuit:
    def __init__(self, url: str):
        self.redis = Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)

    @staticmethod
    def key(source: str) -> str:
        return "v1:fetch:" + hashlib.sha256(f"scout-circuit:{source}".encode()).hexdigest()[:16]

    async def blocked(self, source: str) -> bool:
        return int(await self.redis.get(self.key(source)) or 0) >= 5

    async def finish(self, source: str, successful: bool) -> None:
        key = self.key(source)
        if successful:
            await self.redis.delete(key)
            return
        async with self.redis.pipeline() as pipe:
            pipe.incr(key)
            pipe.expire(key, 1800)
            await pipe.execute()

    async def ping(self) -> bool:
        return bool(await self.redis.ping())

    async def close(self) -> None:
        await self.redis.aclose()


class Scout:
    def __init__(self, tools: str, kb: str, circuit: Circuit, transport: httpx.AsyncBaseTransport | None = None):
        self.tools = tools.rstrip("/")
        self.kb = kb.rstrip("/")
        self.circuit = circuit
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(14, connect=3), transport=transport, trust_env=False)

    async def close(self) -> None:
        await self.client.aclose()

    async def fetch(self, url: str, source: str, run_id: str):
        response = await self.client.post(
            f"{self.tools}/fetch", json={"url": url, "source": source, "run_id": run_id}, headers={"X-Run-Id": run_id},
        )
        if response.status_code == 402:
            try:
                message = response.json()["error"]["message"]
            except (KeyError, TypeError, ValueError):
                message = "Run reached its fetch budget"
            raise FetchBudgetExceeded(message)
        response.raise_for_status()
        document = response.json()
        return json.loads(document["text"]), int(document["sanitiser"]["removed"])

    async def collect(self, source: str, query: str | None, run_id: str) -> tuple[list[IdeaCard], int, int]:
        cards = []
        dropped = removed = 0
        if source == "hackernews":
            ids, removed = await self.fetch(f"{HN}/showstories.json", source, run_id)
            if not isinstance(ids, list):
                raise ValueError("HN returned an invalid story index")
            parallel = asyncio.Semaphore(4)

            async def story(number) -> tuple[IdeaCard | None, int]:
                async with parallel:
                    try:
                        row, blocked = await self.fetch(f"{HN}/item/{int(number)}.json", source, run_id)
                        card = hn_card(row)
                        return (card if not query or query.casefold() in card.text.casefold() else None), blocked
                    except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError, OverflowError):
                        return None, 0

            for card, blocked in await asyncio.gather(*(story(number) for number in ids[:10])):
                if card:
                    cards.append(card)
                else:
                    dropped += 1
                removed += blocked
            return cards, dropped, removed

        if source == "github":
            params = urlencode({"q": f"{query or 'student project'} is:public", "sort": "updated", "per_page": 10})
            result, removed = await self.fetch(f"https://api.github.com/search/repositories?{params}", source, run_id)
            rows, parse = result["items"], github_card
        else:
            params = urlencode({"q": query, "restrict_sr": "true", "limit": 10}) if query else "limit=10"
            method = "search" if query else "new"
            result, removed = await self.fetch(f"https://oauth.reddit.com/r/SideProject/{method}.json?{params}", source, run_id)
            rows, parse = result["data"]["children"], reddit_card
        for row in rows[:10]:
            try:
                cards.append(parse(row))
            except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
                dropped += 1
        return cards, dropped, removed

    async def source(self, source: str, query: str | None, run_id: str) -> dict:
        zero = {"fetched": 0, "cards_added": 0, "dropped": 0, "blocked_injections": 0}
        if await self.circuit.blocked(source):
            return {**zero, "status": "paused"}
        try:
            cards, dropped, removed = await self.collect(source, query, run_id)
            if not cards:
                await self.circuit.finish(source, False)
                return {**zero, "status": "partial", "dropped": dropped, "blocked_injections": removed, "reason": "empty source"}
            response = await self.client.post(
                f"{self.kb}/ingest", headers={"X-Run-Id": run_id},
                json={"source": source, "run_id": run_id, "cards": [card.model_dump(mode="json") for card in cards]},
            )
            response.raise_for_status()
            stored = response.json()
        except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError) as exc:
            LOG.info("Scout %s could not ingest a batch for %s (%s)", source, run_id, type(exc).__name__)
            await self.circuit.finish(source, False)
            reason = f"HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
            return {**zero, "status": "partial", "reason": reason}
        await self.circuit.finish(source, True)
        return {
            "status": "ok", "fetched": len(cards), "cards_added": int(stored["added"]),
            "dropped": dropped + int(stored["dropped"]), "blocked_injections": removed,
        }

    async def run(self, source: str, query: str | None, run_id: str) -> dict:
        chosen = SOURCES if source == "all" else ("hackernews" if source == "hn" else source,)
        rows = await asyncio.gather(*(self.source(name, query, run_id) for name in chosen))
        return {
            "status": "ok" if all(row["status"] == "ok" for row in rows) else "partial",
            "fetched": sum(row["fetched"] for row in rows), "cards_added": sum(row["cards_added"] for row in rows),
            "blocked_injections": sum(row["blocked_injections"] for row in rows), "sources": dict(zip(chosen, rows)),
        }
