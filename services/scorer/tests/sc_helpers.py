"""Test data builders for the M10 suite (imported by name: conftest puts this directory on sys.path)."""

from typing import Any


def evidence(*ids: str) -> list[dict[str, Any]]:
    return [
        {"evidence_id": i, "card_id": i.split("#")[0], "quote": f"quote for {i}", "source": "hackernews", "url": "https://example.com"}
        for i in ids
    ]
