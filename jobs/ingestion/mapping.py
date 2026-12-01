"""Map a RAW fetched record to a candidate card (harness/10): clean -> IdeaCard fields. Returns (candidate, None) or (None, drop_reason)."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from schemas.models import IdeaCard

from .canonical import canonical_url, card_id, dedupe_key
from .clean import clean_text, too_short
from .niches import classify

MAX_TEXT = 6000
PROBLEM_WORDS = re.compile(
    r"\b(struggl\w*|annoying|painful|pain point|frustrat\w*|tired of|wish\w*|hard to|difficult|problem|waste\w*"
    r"|hate|slow|expensive|manual\w*|tedious)\b",
    re.I,
)
SEPARATORS = (" – ", " — ", " - ", ": ", " | ")
SHOW_HN = re.compile(r"^\s*show\s+hn\s*[:\-–—]?\s*", re.I)
CUSTOMER = re.compile(r"\bfor ((?:[\w'-]+ ){0,3}[\w'-]+)", re.I)
STAGE = {"hackernews": "launched", "github": "open_source", "devto": "unknown"}


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) > 20]


def split_title(title: str) -> tuple[str, str]:
    """`Show HN: Foo – a thing for bar` -> (`Foo`, `a thing for bar`). No separator -> the whole title is the name."""
    title = SHOW_HN.sub("", title.strip())
    for sep in SEPARATORS:
        if sep in title:
            head, tail = title.split(sep, 1)
            if 2 <= len(head) <= 60:
                return head.strip(), tail.strip()
    return title[:80].strip(), ""


def name_norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def to_candidate(raw: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    platform = str(raw["platform"])
    title = clean_text(str(raw.get("title") or ""))
    body = clean_text(str(raw.get("body") or ""))
    page_url = str(raw.get("page_url") or "")
    product_url = str(raw.get("product_url") or "")
    primary = page_url if platform == "github" else (product_url or page_url)
    if not primary.startswith(("http://", "https://")):
        return None, "no_url"
    headline = SHOW_HN.sub("", title)  # every Show HN title carries the prefix; keeping it would skew retrieval toward the word "show"
    text = (f"{headline}. {body}" if body else headline)[:MAX_TEXT].strip()
    if too_short(text):
        return None, "too_short"
    name, tagline = split_title(title) if platform != "github" else (str(raw.get("title") or title), "")
    if not name:
        return None, "no_name"
    sentences = _sentences(body)
    one_liner = (tagline or (sentences[0] if sentences else title))[:300]
    problem = " ".join(s for s in sentences if PROBLEM_WORDS.search(s))[:400]
    customer_match = CUSTOMER.search(tagline) or CUSTOMER.search(headline)
    published = str(raw.get("published_at") or "")[:10]
    fetched = str(raw.get("fetched_at") or "")[:10]
    try:
        card = IdeaCard(
            id=card_id(dedupe_key(primary)),
            name=name[:200],
            summary=one_liner,
            problem=problem,
            customer=customer_match.group(1).strip()[:100] if customer_match else "",
            niche_tags=classify(f"{title} {body}"),
            stage=STAGE.get(platform, "unknown"),
            source=platform,
            url=canonical_url(primary),
            published_at=date.fromisoformat(published) if published else None,
            fetched_at=date.fromisoformat(fetched) if fetched else date.today(),
            text=text,
        )
    except (ValueError, TypeError):
        return None, "invalid"
    return {
        "key": dedupe_key(primary),
        "card": card.model_dump(mode="json"),
        "sources": [{"platform": platform, "url": canonical_url(page_url or primary), "fetched_at": fetched or str(date.today())}],
        "signals": raw.get("signals", {}),
    }, None
