import asyncio
import json

import httpx

from services.scouts.src.parsers import github_card, hn_card, reddit_card
from services.scouts.src.scout import Scout


def test_source_parsers_produce_stable_cards():
    hn = hn_card({"id": 4123, "type": "story", "title": "Show HN: a planning tool", "time": 1735689600, "text": "A planning tool"})
    hub = github_card({"html_url": "https://github.com/example/planner", "full_name": "example/planner", "description": "A study planner"})
    reddit = reddit_card({"kind": "t3", "data": {
        "permalink": "/r/SideProject/comments/abc/planner/", "title": "A planner", "selftext": "Scheduling for student teams",
        "created_utc": 1735689600,
    }})
    assert [card.source for card in (hn, hub, reddit)] == ["hackernews", "github", "reddit"]
    assert hn.published_at.isoformat() == "2025-01-01"
    assert reddit.url.startswith("https://www.reddit.com/r/SideProject/")
    assert github_card({"html_url": hub.url, "full_name": hub.name, "description": "Changed description"}).id == hub.id


class MemoryCircuit:
    def __init__(self):
        self.failures = {}

    async def blocked(self, source):
        return self.failures.get(source, 0) >= 5

    async def finish(self, source, successful):
        self.failures[source] = 0 if successful else self.failures.get(source, 0) + 1


def test_partial_run_continues_and_circuit_stops_the_broken_source():
    async def scenario():
        seen = []

        def mock(request):
            seen.append(request)
            if request.url.path == "/ingest":
                return httpx.Response(200, json={"added": 1, "dropped": 0})
            body = json.loads(request.content)
            if body["source"] == "github":
                items = [{"html_url": "https://github.com/example/repo", "full_name": "example/repo", "description": "A project tool"}]
                return httpx.Response(200, json={"text": json.dumps({"items": items}), "sanitiser": {"removed": 0}})
            return httpx.Response(429, headers={"Retry-After": "120"}, json={"error": {"code": "RATE_LIMITED"}})

        scout = Scout("http://tools", "http://kb", MemoryCircuit(), transport=httpx.MockTransport(mock))
        try:
            group = await scout.run("all", "student", "run_test")
            assert group["status"] == "partial" and group["cards_added"] == 1
            for _ in range(4):
                await scout.run("reddit", None, "run_test")
            seen_before = len(seen)
            blocked = await scout.run("reddit", None, "run_test")
            assert blocked["sources"]["reddit"]["status"] == "paused"
            assert len(seen) == seen_before
            assert {request.url.host for request in seen} == {"tools", "kb"}
        finally:
            await scout.close()
    asyncio.run(scenario())
