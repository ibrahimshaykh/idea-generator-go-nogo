import json
import math
from collections import Counter, defaultdict


def distribution(rows: list[dict]) -> dict[str, float]:
    counts: Counter[str] = Counter()
    for row in rows:
        if row["agent"] == "verdict" and row["output"] and not row["error"]:
            try:
                verdict = json.loads(row["output"])["verdict"]
            except (ValueError, KeyError, TypeError):
                continue
            counts[verdict] += 1
    return {key: count / counts.total() for key, count in counts.items()}


def total_variation(today: dict, previous: dict) -> float | None:
    if not today or not previous:
        return None
    return 0.5 * sum(abs(today.get(key, 0) - previous.get(key, 0)) for key in today.keys() | previous.keys())


def summarize(rows: list[dict]) -> dict:
    latencies: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        if row["latency_ms"]:
            latencies[row["agent"]].append(row["latency_ms"])
    for points in latencies.values():
        points.sort()
    verdicts = [row for row in rows if row["agent"] == "verdict" and row["output"] and not row["error"]]
    tool_records = [row for row in rows if row["kind"] == "tool_call"]
    return {
        "cost_per_verdict_usd": sum(row["cost_usd"] for row in rows) / len(verdicts) if verdicts else 0,
        "latency_ms": {agent: {"p50": points[math.ceil(len(points) * .5) - 1], "p95": points[math.ceil(len(points) * .95) - 1]}
                       for agent, points in latencies.items()},
        "cache_hit_rate": sum(row["cache_hit"] for row in tool_records) / len(tool_records) if tool_records else 0,
        "model_fallbacks": sum((row["error"] or "").startswith("fallback:") for row in rows),
        "approvals": dict(Counter(row["tool"] for row in rows if row["tool"] in ("approve", "decline"))),
        "blocked_injections": sum(row["tool"] == "blocked_injection" for row in rows),
        "budget_stops": sum(row["output"] == "stopped_budget" for row in rows),
        "verdict_distribution": distribution(rows),
    }
