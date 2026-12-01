"""Canonical URLs and dedupe keys (harness/10 step 2): `dedupe_key = sha256(canonical_url)`, UNIQUE in the cards table.

Variants that must collapse to ONE key: http vs https, `www.`, upper-case host, utm_* / ref tracking params, fragments, trailing slashes,
`.git` suffixes, and GitHub sub-paths (only `owner/repo` identifies a repository).
"""

from __future__ import annotations

import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit

TRACKING = ("utm_", "ref", "source", "fbclid", "gclid", "mc_", "igshid")
GITHUB_HOSTS = {"github.com"}
HN_HOSTS = {"news.ycombinator.com"}


def _keep(name: str) -> bool:
    lowered = name.lower()
    return not any(lowered == t or (t.endswith("_") and lowered.startswith(t)) for t in TRACKING)


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = parts.path or ""
    if host in GITHUB_HOSTS:
        segments = [s for s in path.split("/") if s]
        if len(segments) >= 2:
            owner, repo = segments[0].lower(), segments[1].lower().removesuffix(".git")
            return f"https://github.com/{owner}/{repo}"
    if host in HN_HOSTS:
        item = dict(parse_qsl(parts.query)).get("id")
        if item:
            return f"https://news.ycombinator.com/item?id={item}"
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if _keep(k)))
    path = path.rstrip("/")
    return f"https://{host}{path}" + (f"?{query}" if query else "")


def dedupe_key(url: str) -> str:
    return hashlib.sha256(canonical_url(url).encode("utf-8")).hexdigest()


def card_id(key: str) -> str:
    """`card_<12 hex>`: stable across runs because it derives from the dedupe key (chunk ids are `<card_id>#c<n>`)."""
    return f"card_{key[:12]}"
