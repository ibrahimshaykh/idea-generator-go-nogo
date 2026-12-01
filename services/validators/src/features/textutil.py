"""Small text helpers shared by the feature functions: tokenising with a light stemmer, Jaccard overlap, domains, month arithmetic."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import urlsplit

STOP = frozenset(
    "a an and are as at be by for from has have i in is it its of on or that the this to was were will with you your we our".split()
    + ["app", "tool"]
)
WORD = re.compile(r"[a-z0-9]+")
PROBLEM = re.compile(
    r"\b(struggl\w*|annoying|painful|pain|frustrat\w*|tired of|wish\w*|hard to|difficult|problem|waste\w*"
    r"|hate|slow|expensive|manual\w*|tedious|late)\b",
    re.I,
)


def stem(word: str) -> str:
    """A deliberately light stemmer (plurals, -ing, -ed): enough to match `reminders` with `reminder` and `tracking` with `tracker`."""
    for suffix, keep in (("ies", "y"), ("ing", ""), ("ers", "er"), ("ed", ""), ("es", ""), ("s", "")):
        if len(word) > len(suffix) + 2 and word.endswith(suffix):
            return word[: -len(suffix)] + keep
    return word


def tokens(text: str) -> set[str]:
    return {stem(w) for w in WORD.findall(text.lower()) if w not in STOP and len(w) > 1}


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def overlap_coefficient(a: set[str], b: set[str]) -> float:
    """|A and B| / min(|A|, |B|): 1.0 when the smaller description is fully contained in the larger one."""
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def coverage(needle: set[str], haystack: set[str]) -> float:
    """Share of `needle` that appears in `haystack` (1.0 = fully covered)."""
    return len(needle & haystack) / len(needle) if needle else 0.0


def domain(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def months_between(earlier: date, later: date) -> float:
    return (later - earlier).days / 30.4375


def parse_day(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None
