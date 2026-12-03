"""Computed features (harness/13): deterministic functions of the idea, the student's profile and KB evidence. No model is involved
here.

Inputs are plain dicts so the functions are trivially testable: `cards` are KB card dicts (`/cards/{id}`: name, summary, customer,
funding_usd, source, url, published_at, sources[{platform, url}]), `evidence` are KB search items. A feature that cannot be
computed is `None`, and the scorer then abstains."""

from __future__ import annotations

import re
from datetime import date
from statistics import median
from typing import Any
from urllib.parse import urlsplit

from .. import effort
from .textutil import PROBLEM, coverage, domain, months_between, overlap_coefficient, parse_day, tokens

DIRECT_COMPETITOR_CONTAINMENT = 0.4  # a card is a direct competitor when the idea contains at least 40 % of its description
MIN_SHARED_TERMS = 2
HOSTING_PLATFORMS = frozenset({"github.com", "news.ycombinator.com", "dev.to", "reddit.com", "medium.com", "producthunt.com", "gitlab.com"})
DUPLICATE_OVERLAP = 0.7
RECENT_MONTHS = 6

RISK_PATTERNS: dict[str, tuple[str, ...]] = {
    "legal_flag": ("copyright", "licen", "scrape", "scraping", "terms of service", "gdpr", "patent", "trademark"),
    "privacy_flag": (
        "personal data",
        "location",
        "email address",
        "health",
        "biometric",
        "user data",
        "tracking",
        "children",
        "kids",
        "photos",
    ),
    "safety_flag": ("medical", "diagnos", "weapon", "self-harm", "emergency", "drug"),
    "platform_dependency_flag": (
        "twitter api",
        "instagram",
        "x api",
        "linkedin",
        "tiktok",
        "chatgpt plugin",
        "app store",
        "play store",
        "whatsapp",
    ),
    "regulated_flag": ("bank", "invest", "insurance", "loan", "credit", "tax advice", "medical", "legal advice"),
}
BLOCKER_PATTERNS: dict[str, tuple[str, ...]] = {
    "scraping a site whose terms forbid it": (
        "scrape linkedin",
        "scraping linkedin",
        "scrape instagram",
        "scrape facebook",
        "bypass paywall",
    ),
    "medical or financial advice without a licence": (
        "medical advice",
        "diagnose patients",
        "diagnose disease",
        "investment advice",
        "financial advice",
    ),
    "minors' personal data": ("children's data", "under 13", "kids' data", "student records of minors"),
    "illegal content or access": ("piracy", "crack software", "ddos", "credential stuffing", "malware", "stalk"),
}
WANTED_SKILL_AREAS = {"ml": 0.2, "llm": 0.2, "devops": 0.15, "payments": 0.1, "mobile": 0.1, "realtime": 0.0}


def idea_text(idea: dict[str, Any]) -> str:
    return " ".join(str(idea.get(k) or "") for k in ("title", "text", "customer")) + " " + " ".join(idea.get("core_features") or [])


def source_key(url: str) -> str:
    """Identity of an independent source.

    A site is one source, except on hosting platforms where every repo, thread or article is its own source.

    `github.com/a/x` and `github.com/b/y` are two independent mentions; two pages of `example.com` are one.
    """
    host = domain(url)
    if host in HOSTING_PLATFORMS:
        return f"{host}{urlsplit(url).path.rstrip('/')}".lower() + (f"?{urlsplit(url).query}" if host == "news.ycombinator.com" else "")
    return host


def independent_sources(cards: list[dict[str, Any]]) -> set[str]:
    out: set[str] = set()
    for card in cards:
        urls = [card.get("url", "")] + [s.get("url", "") for s in card.get("sources", [])]
        out.update(k for k in (source_key(u) for u in urls) if k)
    return out


def platforms(cards: list[dict[str, Any]]) -> set[str]:
    return {s["platform"] for c in cards for s in c.get("sources", []) if s.get("platform")} | {
        c["source"] for c in cards if c.get("source")
    }


def trend_growth(cards: list[dict[str, Any]], today: date) -> float | None:
    """(cards from the last 6 months - cards from the 6 months before) / cards considered; None when under 3 cards carry a date."""
    days = [d for d in (parse_day(c.get("published_at")) for c in cards) if d]
    if len(days) < 3:
        return None
    recent = sum(1 for d in days if months_between(d, today) <= RECENT_MONTHS)
    earlier = sum(1 for d in days if RECENT_MONTHS < months_between(d, today) <= 2 * RECENT_MONTHS)
    return round((recent - earlier) / len(days), 4)


def demand_features(evidence: list[dict[str, Any]], cards: list[dict[str, Any]], today: date) -> dict[str, Any]:
    complaints = sum(1 for e in evidence if PROBLEM.search(e.get("quote", "")))
    return {
        "n_sources": len(independent_sources(cards)),
        "n_platforms": len(platforms(cards)),
        "complaint_count": complaints,
        "trend_growth": trend_growth(cards, today),
    }


def competitors(idea: dict[str, Any], cards: list[dict[str, Any]]) -> list[tuple[dict[str, Any], float]]:
    """KB cards that do the same job: the idea contains at least 40 % of the card's description and they share at least two terms.

    Ranked by that containment. The idea's own card (same name) is excluded. Containment, not Jaccard: a long idea description can never
    reach a high Jaccard against a one-line card, yet the card is a competitor when most of what it says is also what the idea says.
    """
    own = tokens(idea_text(idea))
    title = str(idea.get("title") or "").strip().lower()
    found = []
    for card in cards:
        if card.get("name", "").lower() == title:
            continue
        theirs = tokens(f"{card.get('name', '')} {card.get('summary', '')} {card.get('problem', '')}")
        contained = coverage(theirs, own)
        if contained >= DIRECT_COMPETITOR_CONTAINMENT and len(theirs & own) >= MIN_SHARED_TERMS:
            found.append((card, round(contained, 4)))
    return sorted(found, key=lambda t: -t[1])


def competition_features(idea: dict[str, Any], cards: list[dict[str, Any]]) -> dict[str, Any]:
    found = competitors(idea, cards)
    funding = [c["funding_usd"] for c, _ in found if c.get("funding_usd")]
    return {
        "n_direct_competitors": len(found),
        "competitor_funding_median": float(median(funding)) if funding else 0.0,
        "saturation": round(min(1.0, len(found) / 10), 4),
        "competitor_card_ids": [c["id"] for c, _ in found[:5]],
    }


def stated_features(idea: dict[str, Any]) -> list[str]:
    """The listed core features, or, for an idea typed as prose, the clauses of its description (two to eight, two words or more).
    A one-clause description states no separate features, so the gap stays unknown.

    Used only for the gap measure. The effort estimate keeps its own default, so a long description does not inflate the hours.
    """
    listed = [str(f) for f in (idea.get("core_features") or [])]
    if listed:
        return listed
    clauses = re.split(r"[.;,\n]|\band\b", str(idea.get("text") or ""))
    found = [c.strip() for c in clauses if len(tokens(c)) >= 2][:8]
    return found if len(found) >= 2 else []


def differentiation_features(idea: dict[str, Any], cards: list[dict[str, Any]]) -> dict[str, Any]:
    found = competitors(idea, cards)
    wanted = [tokens(f) for f in stated_features(idea) if tokens(f)]
    if not found or not wanted:
        # no comparable card means nothing to differentiate from (a wide-open gap); no stated features means we cannot judge the gap
        return {
            "gap_coverage": 1.0 if (not found and wanted) else None,
            "feature_overlap_max": 0.0 if not found else None,
            "n_competitors_compared": 0,
        }
    competitor_tokens = [tokens(f"{c.get('name', '')} {c.get('summary', '')} {c.get('text', '')}") for c, _ in found]
    covered_by = [sum(1 for feature in wanted if coverage(feature, t) >= 0.6) for t in competitor_tokens]
    uncovered = sum(1 for feature in wanted if all(coverage(feature, t) < 0.6 for t in competitor_tokens))
    return {
        "gap_coverage": round(uncovered / len(wanted), 4),  # share of the idea's features that no compared competitor offers
        "feature_overlap_max": round(
            max(covered_by) / len(wanted), 4
        ),  # share of the idea's features the closest competitor already offers
        "n_competitors_compared": len(found),
    }


def duplicate_products(idea: dict[str, Any], cards: list[dict[str, Any]]) -> list[dict[str, str]]:
    """KB cards for the same customer that the idea (at least 70 %) contains: the same job for the same person (gate G4)."""
    customer = str(idea.get("customer") or "").strip().lower()
    if not customer:
        return []
    own = tokens(f"{idea.get('title', '')} {idea.get('text', '')}")
    return [
        {"name": c["name"], "card_id": c["id"]}
        for c, _ in competitors(idea, cards)
        if str(c.get("customer") or "").strip().lower() == customer
        and overlap_coefficient(own, tokens(f"{c.get('name', '')} {c.get('summary', '')} {c.get('problem', '')}")) >= DUPLICATE_OVERLAP
    ]


def feasibility_features(idea: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    est = effort.estimate([str(f) for f in (idea.get("core_features") or [])])
    hours = float(est["hours"])  # type: ignore[arg-type]
    available = float(profile["hours_per_week"]) * float(profile["weeks_available"]) * float(profile["team_size"])
    required = list(est["skills"])  # type: ignore[call-overload]
    return {
        "estimated_effort_hours": hours,
        "available_hours": round(available, 2),
        "hours_margin_ratio": round(available / hours, 4) if hours else None,
        "skill_match_ratio": round(effort.skills_covered(required, profile.get("skills", [])), 4),
        "compute_fit": effort.compute_fit(bool(est["needs_gpu"]), str(profile.get("compute", "laptop"))),
        "required_skills": required,
    }


def risk_features(idea: dict[str, Any], evidence: list[dict[str, Any]]) -> dict[str, Any]:
    text = (idea_text(idea) + " " + " ".join(e.get("quote", "") for e in evidence)).lower()
    flags = {name: int(any(p in text for p in patterns)) for name, patterns in RISK_PATTERNS.items()}
    blockers = [label for label, patterns in BLOCKER_PATTERNS.items() if any(p in idea_text(idea).lower() for p in patterns)]
    return {**flags, "n_flags": sum(flags.values()), "n_blockers": len(blockers), "blockers": blockers}


def learning_features(idea: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    est = effort.estimate([str(f) for f in (idea.get("core_features") or [])])
    interests = [tokens(i) for i in profile.get("interests", []) if tokens(i)]
    idea_tokens = tokens(idea_text(idea))
    required = list(est["skills"]) or effort.skills_in(idea_text(idea))  # type: ignore[call-overload]
    cv = 0.5 + sum(WANTED_SKILL_AREAS.get(s, 0.0) for s in required) + (0.1 if profile.get("goal") == "portfolio" else 0.0)
    return {
        "interest_overlap_ratio": round(sum(1 for i in interests if coverage(i, idea_tokens) >= 0.5) / len(interests), 4)
        if interests
        else None,
        "skill_overlap_ratio": round(effort.skills_covered(required, profile.get("skills", [])), 4) if required else None,
        "goal_fit": 1.0 if profile.get("goal") in ("portfolio", "startup", "course_project") else 0.5,
        "cv_value": round(min(1.0, cv), 4),
    }
