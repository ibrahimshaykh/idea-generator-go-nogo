"""Source fetchers: Hacker News (Show HN), GitHub repositories, DEV (#showdev). Each yields RAW record dicts (see mapping.py for the shape).

Every fetcher is resumable and polite: it appends to `output/raw/<source>.jsonl` and skips records already present, so an interrupted run
continues instead of re-fetching. Public APIs only; no keys; no HTML scraping.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .fetch import get_json, get_text

RAW_DIR = Path("output/raw")
HN_SEARCH = "https://hn.algolia.com/api/v1/search"
GITHUB_SEARCH = "https://api.github.com/search/repositories"
DEVTO_ARTICLES = "https://dev.to/api/articles"

GITHUB_TOPICS = [
    "saas",
    "productivity",
    "note-taking",
    "task-management",
    "habit-tracker",
    "personal-finance",
    "budgeting",
    "invoicing",
    "e-commerce",
    "education",
    "e-learning",
    "flashcards",
    "language-learning",
    "chatbot",
    "llm",
    "rag",
    "ai-assistant",
    "developer-tools",
    "cli",
    "code-review",
    "devops",
    "kubernetes",
    "monitoring",
    "observability",
    "self-hosted",
    "privacy",
    "password-manager",
    "analytics",
    "dashboard",
    "data-visualization",
    "health",
    "fitness",
    "meditation",
    "travel",
    "recipe",
    "calendar",
    "scheduling",
    "crm",
    "project-management",
    "time-tracking",
    "open-source-alternative",
    "browser-extension",
    "mobile-app",
    "game",
    "music",
    "podcast",
    "video",
    "photo-editing",
    "accessibility",
    "smart-home",
    "iot",
    "automation",
    "workflow",
    "no-code",
    "low-code",
    "api",
    "email",
    "newsletter",
    "blogging",
    "cms",
    "social-network",
    "community",
    "forum",
    "messaging",
    "collaboration",
    "whiteboard",
]


def _seen_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def _append(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _months(start: tuple[int, int], end: tuple[int, int]) -> Iterator[tuple[int, int]]:
    year, month = start
    while (year, month) <= end:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _epoch(year: int, month: int) -> int:
    return int(datetime(year, month, 1, tzinfo=UTC).timestamp())


def collect_hn(limit: int, per_month: int = 28, log: Callable[[str], None] = print) -> int:
    """Show HN stories (platform: hackernews), best-scored per month so quality beats volume."""
    path = RAW_DIR / "hackernews.jsonl"
    seen, added = _seen_ids(path), 0
    for year, month in _months((2023, 1), (2026, 11)):
        if added >= limit:
            break
        ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
        params = {
            "tags": "show_hn",
            "hitsPerPage": per_month,
            "numericFilters": f"points>=8,created_at_i>={_epoch(year, month)},created_at_i<{_epoch(ny, nm)}",
        }
        data = get_json(HN_SEARCH, params, delay=0.4)
        for hit in (data or {}).get("hits", []):
            rid = f"hn-{hit['objectID']}"
            if rid in seen:
                continue
            seen.add(rid)
            _append(
                path,
                {
                    "id": rid,
                    "platform": "hackernews",
                    "page_url": f"https://news.ycombinator.com/item?id={hit['objectID']}",
                    "product_url": hit.get("url") or "",
                    "title": hit.get("title") or "",
                    "body": hit.get("story_text") or "",
                    "published_at": (hit.get("created_at") or "")[:10],
                    "fetched_at": _now(),
                    "signals": {"points": hit.get("points") or 0, "comments": hit.get("num_comments") or 0},
                },
            )
            added += 1
        log(f"hn {year}-{month:02d}: total new {added}")
    return added


def collect_github(limit: int, per_topic: int = 40, log: Callable[[str], None] = print) -> int:
    """GitHub repositories by topic (platform: github); description + topics + the first part of the README."""
    path = RAW_DIR / "github.jsonl"
    seen, added = _seen_ids(path), 0
    for topic in GITHUB_TOPICS:
        if added >= limit:
            break
        params = {"q": f"topic:{topic} stars:>=25 archived:false", "sort": "stars", "order": "desc", "per_page": per_topic}
        data = get_json(GITHUB_SEARCH, params, delay=7.0)  # unauthenticated search allows 10 requests per minute
        for repo in (data or {}).get("items", []):
            rid = f"gh-{repo['id']}"
            if rid in seen or not repo.get("description"):
                continue
            seen.add(rid)
            full = repo["full_name"]
            readme = get_text(f"https://raw.githubusercontent.com/{full}/HEAD/README.md", delay=0.3, max_bytes=6000) or ""
            _append(
                path,
                {
                    "id": rid,
                    "platform": "github",
                    "page_url": repo["html_url"],
                    "product_url": repo.get("homepage") or "",
                    "title": repo["name"],
                    "body": f"{repo['description']}\n\nTopics: {', '.join(repo.get('topics') or [])}\n\n{readme}",
                    "published_at": (repo.get("created_at") or "")[:10],
                    "fetched_at": _now(),
                    "signals": {"stars": repo.get("stargazers_count", 0), "forks": repo.get("forks_count", 0), "topic": topic},
                },
            )
            added += 1
        log(f"github topic={topic}: total new {added}")
    return added


def collect_devto(limit: int, log: Callable[[str], None] = print) -> int:
    """DEV articles tagged #showdev (platform: devto): launches and side projects described by their makers."""
    path = RAW_DIR / "devto.jsonl"
    seen, added = _seen_ids(path), 0
    for tag in ("showdev", "sideproject", "buildinpublic", "startup"):
        for page in range(1, 12):
            if added >= limit:
                return added
            articles = get_json(DEVTO_ARTICLES, {"tag": tag, "per_page": 100, "page": page, "top": 365}, delay=0.5)
            if not articles:
                break
            for article in articles:
                rid = f"devto-{article['id']}"
                if rid in seen:
                    continue
                seen.add(rid)
                detail = get_json(f"{DEVTO_ARTICLES}/{article['id']}", delay=0.35) or {}
                _append(
                    path,
                    {
                        "id": rid,
                        "platform": "devto",
                        "page_url": article["url"],
                        "product_url": "",
                        "title": article["title"],
                        "body": f"{article.get('description') or ''}\n\n{(detail.get('body_markdown') or '')[:3500]}",
                        "published_at": (article.get("published_at") or "")[:10],
                        "fetched_at": _now(),
                        "signals": {"reactions": article.get("public_reactions_count", 0), "tag": tag},
                    },
                )
                added += 1
            log(f"devto tag={tag} page={page}: total new {added}")
    return added


COLLECTORS: dict[str, Callable[..., int]] = {"hackernews": collect_hn, "github": collect_github, "devto": collect_devto}


def collect(source: str, limit: int) -> int:
    started = time.time()
    count = COLLECTORS[source](limit)
    print(f"{source}: {count} new raw records in {time.time() - started:.0f}s")
    return count
