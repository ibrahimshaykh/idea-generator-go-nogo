"""Test data builders for the M6 suite (imported by name: conftest puts this directory on sys.path)."""

from datetime import UTC, datetime
from typing import Any

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def card(
    n: int,
    name: str,
    summary: str,
    text: str = "",
    source: str = "hackernews",
    niche: str = "productivity",
    published: str = "2026-10-01",
    fetched: str = "2026-11-30",
    sources: list[str] | None = None,
) -> dict[str, Any]:
    cid = f"card_{n:04x}"
    return {
        "id": cid,
        "name": name,
        "summary": summary,
        "problem": "",
        "customer": "",
        "niche_tags": [niche],
        "stage": "launched",
        "source": source,
        "url": f"https://example.com/{n}",
        "published_at": published,
        "fetched_at": fetched,
        "text": text or f"{name}. {summary}",
        "sources": [{"platform": p, "url": f"https://{p}.example/{n}", "fetched_at": fetched} for p in (sources or [source])],
    }
