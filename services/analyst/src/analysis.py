"""The M7 pipeline as one pure function: cards in -> named niches, monthly series, trend status, gap list, per-niche features for M9.
Deterministic."""

from __future__ import annotations

from datetime import date
from statistics import median
from typing import Any

from . import config
from .cluster import MISC, build_niches, nearest_niches
from .textvec import Vectorizer
from .trends import classify, monthly_series, percentile, six_month_growth


def card_text(card: dict[str, Any]) -> str:
    return f"{card['name']}. {card.get('summary', '')}. {card.get('problem', '')}. {str(card.get('text', ''))[:500]}"


def analyse(cards: list[dict[str, Any]], today: date, k: int = 48) -> dict[str, Any]:
    """`cards`: id, name, summary, problem, text, published_at, stage, funding_usd, source, url, n_sources."""
    from .gaps import mine_gaps

    niches, misc = build_niches([{"id": c["id"], "text": card_text(c)} for c in cards], k=k, min_size=config.MIN_NICHE_SIZE)
    primary = {card_id: n.niche_id for n in niches for card_id in n.members}
    primary.update({card_id: MISC for card_id in misc})
    by_id = {c["id"]: c for c in cards}
    labelled = [{**c, "niche": primary.get(c["id"], MISC)} for c in cards]

    vectorizer = Vectorizer([card_text(c) for c in cards])
    tags: dict[str, list[str]] = {}
    for card in cards:
        nearest = nearest_niches(vectorizer.transform(card_text(card)), niches, 2)
        tags[card["id"]] = (
            [primary[card["id"]], *[n for n in nearest if n != primary[card["id"]]]][:2] if primary[card["id"]] != MISC else [MISC]
        )

    series = monthly_series(labelled, today)
    sizes = [len(n.members) for n in niches]
    p75 = percentile(sizes, config.SATURATED_SIZE_PERCENTILE)
    out_niches = []
    for niche in niches:
        funding = [by_id[i]["funding_usd"] for i in niche.members if by_id[i].get("funding_usd")]
        s = series.get(niche.niche_id) or monthly_series([], today).get(niche.niche_id) or []
        if not s:
            from .trends import window

            s = [{"month": m.isoformat(), "launches": 0, "mentions": 0} for m in window(today)]
        # the current month is still filling up (on the 1st it is empty), so trends are judged on complete months only
        verdict = classify(s[:-1], len(niche.members), p75, len(funding))
        rank = sum(1 for x in sizes if x <= len(niche.members)) / len(sizes)
        out_niches.append(
            {
                "id": niche.niche_id,
                "name": niche.name,
                "size": len(niche.members),
                "status": verdict["status"],
                "trend_slope": verdict["trend_slope"],
                "p_value": verdict["p_value"],
                "series": s,
                "terms": niche.terms,
                "features": {
                    "n_competitors_in_niche": len(niche.members),
                    "saturation": round(rank, 4),
                    "trend_growth": six_month_growth(s),
                    "funding_median_usd": float(median(funding)) if funding else 0.0,
                },
                "top_cards": sorted(niche.members, key=lambda i: (str(by_id[i].get("published_at") or ""), i), reverse=True)[:10],
            }
        )
    return {
        "niches": out_niches,
        "misc": misc,
        "assignment": primary,
        "tags": tags,
        "gaps": mine_gaps(labelled),
        "computed_for": today.isoformat(),
    }
