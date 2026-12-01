"""Builders and fakes for the M9 suite (imported by name: conftest puts this directory on sys.path)."""

import asyncio
from datetime import date
from typing import Any

from m9.agents import Deps
from m10.backends import Scorer as RealScorer

TODAY = date(2026, 12, 1)
RUBRICS = {"demand_pain": 1, "competition": 1, "differentiation": 1, "feasibility": 1, "risk": 1, "learning": 1}

PROFILE = {
    "user_id": "u1",
    "skills": ["python", "react", "sql"],
    "hours_per_week": 10,
    "weeks_available": 12,
    "team_size": 1,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": ["invoicing", "freelancers"],
}
IDEA = {
    "title": "Invoice chaser",
    "text": "Reminders that chase late invoice payments for freelancers",
    "core_features": ["invoice list", "payment reminders by email", "dashboard of overdue invoices"],
    "customer": "freelancers",
    "niche": "fintech",
    "named_competitors": [],
}


def card(
    n: int, name: str, summary: str, *, source: str = "hackernews", host: str | None = None, published: str = "2026-10-01", **extra: Any
) -> dict[str, Any]:
    host = host or f"site{n}.example.com"
    return {
        "id": f"card_{n:04x}",
        "name": name,
        "summary": summary,
        "problem": "",
        "customer": extra.pop("customer", ""),
        "source": source,
        "url": f"https://{host}/{n}",
        "published_at": published,
        "text": summary,
        "sources": [{"platform": source, "url": f"https://{host}/{n}", "fetched_at": "2026-11-30"}],
        **extra,
    }


def item(c: dict[str, Any], quote: str | None = None, chunk: int = 0) -> dict[str, Any]:
    return {
        "evidence_id": f"{c['id']}#c{chunk}",
        "card_id": c["id"],
        "quote": quote or c["summary"],
        "source": c["source"],
        "url": c["url"],
        "retrieved_at": "2026-12-01T00:00:00Z",
        "card_name": c["name"],
    }


class FakeKB:
    def __init__(self, cards: list[dict[str, Any]], missing: set[str] | None = None, delay: float = 0.0) -> None:
        self.cards = {c["id"]: c for c in cards}
        self.missing_names = missing or set()
        self.delay = delay
        self.searches: list[str] = []
        self.card_fetches = 0
        self.fail = False

    async def search(self, query: str, k: int, run_id: str, filters: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        from m9.clients import UpstreamError

        self.searches.append(query if not filters else f"{query} |{filters['source'][0]}")
        if self.fail:
            raise UpstreamError("kb down")
        await asyncio.sleep(self.delay)
        pool = [c for c in self.cards.values() if not filters or c["source"] in filters["source"]]
        return [item(c, f"{c['summary']} They struggle with late payments.") for c in pool[:k]]

    async def card(self, card_id: str) -> dict[str, Any] | None:
        self.card_fetches += 1
        return self.cards.get(card_id)

    async def competitors_check(self, names: list[str]) -> dict[str, Any]:
        return {
            "found": {n: "card_x" for n in names if n not in self.missing_names},
            "missing": [n for n in names if n in self.missing_names],
        }


class RulesScorer:
    """The REAL M10 rule scorer behind the M9 client interface, so M9's features meet M10's anchors with no network."""

    def __init__(self, delay: float = 0.0) -> None:
        self.real = RealScorer("rules")
        self.delay = delay
        self.calls: list[dict[str, Any]] = []
        self.active = 0
        self.max_active = 0

    async def score(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(payload)
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            await asyncio.sleep(self.delay)
            dimension = payload["rubric"].split("@")[0]
            return self.real.score(dimension, payload["rubric"], "", payload["evidence"], payload["features"])
        finally:
            self.active -= 1


class ScriptedScorer:
    """Returns queued answers (or raises queued exceptions) regardless of the payload."""

    def __init__(self, *answers: Any) -> None:
        self.answers, self.calls = list(answers), 0

    async def score(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        out = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(out, Exception):
            raise out
        return dict(out)


def deps(kb: Any, scorer: Any, timeout: float = 5.0) -> Deps:
    return Deps(kb, scorer, RUBRICS, lambda: TODAY, timeout)


CORPUS = [
    card(
        1,
        "Paymo Reminder",
        "Invoice reminders for freelancers who chase late payments",
        source="hackernews",
        customer="freelancers",
        published="2026-10-15",
    ),
    card(
        2,
        "FreshChase",
        "Automatic payment reminders and overdue invoice tracking for freelancers",
        source="github",
        customer="freelancers",
        published="2026-09-20",
    ),
    card(3, "BillBuddy", "Simple invoicing for small teams", source="devto", published="2025-04-01"),
    card(4, "Kubeview", "A dashboard to monitor Kubernetes clusters", source="github", published="2024-01-01"),
]
