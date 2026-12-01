"""Monthly series and trend classification (harness/11): rising / flat / saturated, deterministic, no numpy.

`mentions` are card_sources rows by month, `launches` are launched-stage cards by month, over a 24-month window with explicit
zeros. Rising needs a positive normalised OLS slope AND a significant Mann-Kendall test over the last 12 months; saturated needs a
large niche, flat or falling launches and several funded incumbents. `misc` is never classified."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from typing import Any

from . import config


def month_start(day: date) -> date:
    return date(day.year, day.month, 1)


def window(today: date, months: int = config.WINDOW_MONTHS) -> list[date]:
    year, month = today.year, today.month
    out = []
    for _ in range(months):
        out.append(date(year, month, 1))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return list(reversed(out))


def _parse(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def monthly_series(cards: list[dict[str, Any]], today: date) -> dict[str, list[dict[str, Any]]]:
    """niche_id -> [{month, launches, mentions}] for every month of the window (zeros included).

    Cards need `niche`, `published_at`, `stage` and `n_sources`.
    """
    months = window(today)
    index = {m: i for i, m in enumerate(months)}
    table: dict[str, list[list[int]]] = defaultdict(lambda: [[0, 0] for _ in months])
    for card in cards:
        niche, day = card.get("niche"), _parse(card.get("published_at"))
        if not niche or niche == "misc" or day is None or month_start(day) not in index:
            continue
        row = table[niche][index[month_start(day)]]
        row[1] += max(1, int(card.get("n_sources", 1)))
        if card.get("stage") in config.LAUNCH_STAGES:
            row[0] += 1
    return {
        n: [{"month": m.isoformat(), "launches": r[0], "mentions": r[1]} for m, r in zip(months, rows)] for n, rows in sorted(table.items())
    }


def normalised_slope(values: list[float]) -> float:
    """OLS slope of `values` against 0..n-1, divided by the mean (so a niche of any size is comparable)."""
    n = len(values)
    mean = sum(values) / n if n else 0.0
    if n < 2 or mean == 0:
        return 0.0
    x_mean = (n - 1) / 2
    denom = sum((i - x_mean) ** 2 for i in range(n))
    return sum((i - x_mean) * (v - mean) for i, v in enumerate(values)) / denom / mean


def mann_kendall_p(values: list[float]) -> float:
    """Two-sided p-value of the Mann-Kendall trend test (normal approximation with tie correction); 1.0 when there is no variation."""
    n = len(values)
    if n < 4:
        return 1.0
    s = sum((values[j] > values[i]) - (values[j] < values[i]) for i in range(n) for j in range(i + 1, n))
    ties: dict[float, int] = defaultdict(int)
    for v in values:
        ties[v] += 1
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in ties.values())) / 18
    if var <= 0:
        return 1.0
    z = (s - 1) / math.sqrt(var) if s > 0 else (s + 1) / math.sqrt(var) if s < 0 else 0.0
    return float(2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2)))))


def percentile(values: list[int], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = q * (len(ordered) - 1)
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def classify(series: list[dict[str, Any]], size: int, size_p75: float, funded_incumbents: int) -> dict[str, Any]:
    recent = [float(r["mentions"]) for r in series[-config.TREND_MONTHS :]]
    launches = [float(r["launches"]) for r in series[-config.TREND_MONTHS :]]
    slope, p = normalised_slope(recent), mann_kendall_p(recent)
    launch_slope = normalised_slope(launches)
    if slope > config.RISING_SLOPE and p < config.RISING_P:
        status = "rising"
    elif size > size_p75 and launch_slope <= 0.0 and funded_incumbents >= config.SATURATED_MIN_FUNDED:
        status = "saturated"
    else:
        status = "flat"
    return {"status": status, "trend_slope": round(slope, 4), "p_value": round(p, 4), "launch_slope": round(launch_slope, 4)}


def six_month_growth(series: list[dict[str, Any]]) -> float | None:
    """(mentions in the last 6 months - mentions in the 6 before) / mentions in the 12 months; None when the niche has no mentions."""
    mentions = [r["mentions"] for r in series]
    last, before = sum(mentions[-6:]), sum(mentions[-12:-6])
    total = last + before
    return round((last - before) / total, 4) if total else None
