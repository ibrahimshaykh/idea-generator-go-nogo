import hashlib
from datetime import UTC, date, datetime
from urllib.parse import quote, urlsplit, urlunsplit

from schemas.models import IdeaCard


def make_card(source: str, url: str, name: str, summary: str, published: date | None) -> IdeaCard:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Expected a public HTTPS card URL")
    clean_url = urlunsplit(("https", parsed.hostname.lower(), parsed.path.rstrip("/") or "/", parsed.query, ""))
    identifier = hashlib.sha256(clean_url.encode()).hexdigest()[:24]
    return IdeaCard(
        id=f"card_{identifier}", name=name[:200], summary=(summary or name)[:500], source=source, url=clean_url,
        fetched_at=datetime.now(UTC).date(), published_at=published, text=(name + "\n" + summary)[:8000],
    )


def hn_card(row: dict) -> IdeaCard:
    if row.get("type") != "story" or row.get("dead") or row.get("deleted"):
        raise ValueError("HN item is not a public story")
    url = row.get("url") or f"https://news.ycombinator.com/item?id={int(row['id'])}"
    return make_card("hackernews", url, row["title"], row.get("text") or "", datetime.fromtimestamp(row["time"], UTC).date())


def github_card(row: dict) -> IdeaCard:
    if row.get("private") or urlsplit(row["html_url"]).hostname != "github.com":
        raise ValueError("Repository is not a public GitHub repository")
    created = row.get("created_at")
    return make_card(
        "github", row["html_url"], row["full_name"], row.get("description") or "",
        datetime.fromisoformat(created).date() if created else None,
    )


def reddit_card(row: dict) -> IdeaCard:
    data = row["data"]
    permalink = data["permalink"]
    if row.get("kind") != "t3" or data.get("over_18") or not permalink.startswith("/r/"):
        raise ValueError("Reddit item is not a public topic post")
    url = "https://www.reddit.com" + quote(permalink, safe="/-_'")
    return make_card(
        "reddit", url, data["title"], data.get("selftext") or "", datetime.fromtimestamp(data["created_utc"], UTC).date(),
    )
