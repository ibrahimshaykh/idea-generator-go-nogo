"""Synthetic KB for the M7 suite: three clear topics with 20 cards each, plus a 5-card topic that is too small to be a niche."""

from datetime import date
from typing import Any

TODAY = date(2026, 12, 15)
TOPICS = {
    "habit": ["habit", "streak", "daily", "goal", "routine", "checkin"],
    "kubernetes": ["kubernetes", "cluster", "pod", "helm", "deploy", "monitoring"],
    "flashcards": ["flashcard", "anki", "spaced", "repetition", "deck", "memorize"],
    "tiny": ["quantum", "origami", "robot", "sculpture", "marble", "lathe"],
}
COMPLAINTS = {
    "habit": "Existing trackers are too slow to sync and I hate losing my streak data.",
    "kubernetes": "Dashboards are missing a way to see failing pods and the interface is annoying.",
    "flashcards": "Reviewing decks is tedious and there is no way to import cards from notes.",
}


def card(i: int, topic: str, months_ago: int = 3, stage: str = "launched", funding: int | None = None, problem: str = "") -> dict[str, Any]:
    words = TOPICS[topic]
    year, month = TODAY.year, TODAY.month - months_ago
    while month <= 0:
        year, month = year - 1, month + 12
    text = f"{words[i % 6]} {words[(i + 1) % 6]} {words[(i + 2) % 6]} app number {i} for {words[(i + 3) % 6]} people"
    return {
        "id": f"card_{topic[:2].encode().hex()}{i:04x}",
        "name": f"{topic.title()}{i}",
        "summary": text,
        "problem": problem,
        "text": text,
        "published_at": date(year, month, 10).isoformat(),
        "stage": stage,
        "funding_usd": funding,
        "source": "hackernews",
        "url": f"https://example.com/{topic}/{i}",
        "n_sources": 1,
    }


def corpus() -> list[dict[str, Any]]:
    cards = []
    for topic in ("habit", "kubernetes", "flashcards"):
        cards += [card(i, topic, months_ago=i % 12, problem=COMPLAINTS[topic]) for i in range(20)]
    cards += [card(i, "tiny") for i in range(5)]
    return cards
