"""The four scorers (harness/13): features (code) + judgement (M10) + the evidence rule, run in parallel, each with its own timeout.

  S1 Demand and Pain          -> demand_pain
  S2 Competition/Differentiation -> competition, differentiation
  S3 Feasibility for this student -> feasibility, learning   (both profile-driven)
  S4 Risk                     -> risk

A scorer that fails, times out, cites an evidence id that was never retrieved, or contradicts its own features yields that
dimension ABSTAINED: M11 turns an abstention into INSUFFICIENT_EVIDENCE. Nothing here decides a verdict."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from .clients import KB, Scorer, UpstreamError
from .features import compute as fx

DIMENSIONS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
GROUPS: dict[str, tuple[str, ...]] = {
    "demand": ("demand_pain",),
    "competition": ("competition", "differentiation"),
    "feasibility": ("feasibility", "learning"),
    "risk": ("risk",),
}
SCORER_TIMEOUT = 30.0
EVIDENCE_PLATFORMS = (
    "hackernews",
    "github",
    "devto",
)  # demand evidence is drawn from each platform so independence across platforms is observable
COMPETITOR_CONFIDENCE_PENALTY = 0.2


@dataclass
class Deps:
    kb: KB
    scorer: Scorer
    rubric_versions: dict[str, int]
    today: Callable[[], date]
    timeout: float = SCORER_TIMEOUT
    platforms: tuple[str, ...] = EVIDENCE_PLATFORMS

    def rubric(self, dimension: str) -> str:
        return f"{dimension}@v{self.rubric_versions[dimension]}"


def abstained(dimension: str, rubric: str, reason: str, features: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "dimension": dimension,
        "score": None,
        "confidence": 0.0,
        "evidence_ids": [],
        "features": features or {},
        "reason": f"abstained: {reason}",
        "rubric_version": rubric,
        "model": "n/a",
        "abstained": True,
    }


def post_validate(dimension: str, answer: dict[str, Any], retrieved_ids: set[str], features: dict[str, Any]) -> str | None:
    """None when the scorer's answer is usable; otherwise the reason it was rejected (the agent retries once, then abstains)."""
    if answer.get("abstained"):
        return None
    score, confidence, ids = answer.get("score"), answer.get("confidence"), answer.get("evidence_ids")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 5:
        return "score_out_of_range"
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        return "confidence_out_of_range"
    if not isinstance(ids, list) or not ids:
        return "no_evidence_ids"
    if not set(ids) <= retrieved_ids:
        return "fabricated_evidence_id"
    n = features
    margin = n.get("hours_margin_ratio")
    contradictions = {
        "demand_pain": (n.get("n_sources") == 0 and score >= 3),
        "competition": ((n.get("n_direct_competitors") or 0) >= 8 and score >= 4),
        "differentiation": ((n.get("feature_overlap_max") or 0) >= 0.95 and score >= 3),
        "feasibility": (margin is not None and margin < 0.5 and score >= 3),
        "risk": ((n.get("n_blockers") or 0) >= 1 and score >= 3),
        "learning": False,
    }
    return "score_contradicts_features" if contradictions[dimension] else None


class Run:
    """One /validate-idea call: shares retrieved evidence and fetched cards between the scorers so each KB request is made once."""

    def __init__(
        self, deps: Deps, idea: dict[str, Any], profile: dict[str, Any], run_id: str, evidence: list[dict[str, Any]] | None
    ) -> None:
        self.deps, self.idea, self.profile, self.run_id = deps, idea, profile, run_id
        self.preset = evidence
        self._cards: dict[str, dict[str, Any]] = {}
        self._cards_lock = asyncio.Lock()
        self.cards_used: dict[str, dict[str, Any]] = {}

    async def evidence_for(self, query: str, k: int, per_platform: bool = False) -> list[dict[str, Any]]:
        if self.preset is not None:
            return self.preset
        if not per_platform:
            return await self.deps.kb.search(query, k, self.run_id)
        each = max(2, k // len(self.deps.platforms))
        batches = await asyncio.gather(*(self.deps.kb.search(query, each, self.run_id, {"source": [p]}) for p in self.deps.platforms))
        merged: dict[str, dict[str, Any]] = {}
        for item in (i for batch in batches for i in batch):
            merged.setdefault(item["evidence_id"], item)
        return list(merged.values())

    async def cards_for(self, evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for card_id in dict.fromkeys(e["card_id"] for e in evidence):
            async with self._cards_lock:
                if card_id not in self._cards:
                    card = await self.deps.kb.card(card_id)
                    if card is not None:
                        self._cards[card_id] = card
            if card_id in self._cards:
                out.append(self._cards[card_id])
                self.cards_used[card_id] = self._cards[card_id]
        return out

    async def competitor_rule(self, dimension: str, answer: dict[str, Any], names: list[str]) -> dict[str, Any]:
        """Guide 12 #4: a named competitor must exist as a KB card. Unknown names are stripped from the reason and cost 0.2 confidence."""
        if not names or dimension not in ("competition", "differentiation"):
            return answer
        result = await self.deps.kb.competitors_check(names)
        missing = [n for n in result.get("missing", []) if n]
        if not missing:
            return answer
        reason = answer["reason"]
        for name in missing:
            reason = reason.replace(name, "[unverified competitor removed]")
        features = {**answer["features"], "unverified_competitors": ";".join(missing)}  # DimensionScore.features holds scalars only
        return {
            **answer,
            "reason": reason,
            "features": features,
            "confidence": round(max(0.0, answer["confidence"] - COMPETITOR_CONFIDENCE_PENALTY), 4),
        }

    async def score_dimension(
        self, dimension: str, evidence: list[dict[str, Any]], features: dict[str, Any], names: list[str]
    ) -> dict[str, Any]:
        rubric = self.deps.rubric(dimension)
        ids = {e["evidence_id"] for e in evidence}
        payload: dict[str, Any] = {
            "rubric": rubric,
            "idea": {"title": self.idea.get("title", ""), "text": self.idea.get("text", "")},
            "evidence": evidence,
            "features": {k: v for k, v in features.items() if isinstance(v, (int, float, str, bool)) or v is None},
            "profile": self.profile,
            "run_id": self.run_id,
        }
        error = "no_answer"
        for _attempt in range(2):  # one retry on a post-validation failure, then abstain
            answer = await self.deps.scorer.score(payload)
            error = post_validate(dimension, answer, ids, features) or ""
            if not error:
                final = {
                    "dimension": dimension,
                    "score": answer.get("score"),
                    "confidence": float(answer.get("confidence") or 0.0),
                    "evidence_ids": list(answer.get("evidence_ids") or []),
                    "features": payload["features"],
                    "reason": str(answer.get("reason") or ""),
                    "rubric_version": rubric,
                    "model": str(answer.get("model") or "unknown"),
                    "abstained": bool(answer.get("abstained")),
                }
                return final if final["abstained"] else await self.competitor_rule(dimension, final, names)
        return abstained(dimension, rubric, f"the scorer's answer was rejected twice ({error})", payload["features"])

    # ---------------------------------------------------------------- the four scorers
    async def s1_demand(self) -> list[dict[str, Any]]:
        evidence = await self.evidence_for(f"{self.idea.get('title', '')} {self.idea.get('text', '')}", 12, per_platform=True)
        cards = await self.cards_for(evidence)
        return [await self.score_dimension("demand_pain", evidence, fx.demand_features(evidence, cards, self.deps.today()), [])]

    async def s2_competition(self) -> list[dict[str, Any]]:
        features_text = " ".join(self.idea.get("core_features") or [])
        evidence = await self.evidence_for(f"{self.idea.get('title', '')} {features_text} {self.idea.get('customer', '')}", 20)
        cards = await self.cards_for(evidence)
        names = [str(n) for n in self.idea.get("named_competitors") or []]
        return [
            await self.score_dimension("competition", evidence, fx.competition_features(self.idea, cards), names),
            await self.score_dimension("differentiation", evidence, fx.differentiation_features(self.idea, cards), names),
        ]

    async def s3_feasibility(self) -> list[dict[str, Any]]:
        evidence = await self.evidence_for(f"{self.idea.get('title', '')} build open source implementation", 5)
        return [
            await self.score_dimension("feasibility", evidence, fx.feasibility_features(self.idea, self.profile), []),
            await self.score_dimension("learning", evidence, fx.learning_features(self.idea, self.profile), []),
        ]

    async def s4_risk(self) -> list[dict[str, Any]]:
        evidence = await self.evidence_for(f"{self.idea.get('title', '')} privacy legal terms of service risks", 5)
        return [await self.score_dimension("risk", evidence, fx.risk_features(self.idea, evidence), [])]

    def scorers(self) -> dict[str, Callable[[], Any]]:
        return {"demand": self.s1_demand, "competition": self.s2_competition, "feasibility": self.s3_feasibility, "risk": self.s4_risk}


async def guarded(run: Run, group: str, job: Callable[[], Any]) -> list[dict[str, Any]]:
    """Run one scorer with its own timeout; any failure abstains exactly the dimensions that scorer owns."""
    try:
        return list(await asyncio.wait_for(job(), timeout=run.deps.timeout))
    except (TimeoutError, UpstreamError, KeyError, ValueError, TypeError) as exc:
        reason = "timed out" if isinstance(exc, TimeoutError) else f"{type(exc).__name__}: {exc}"[:160]
        return [abstained(d, run.deps.rubric(d), f"scorer {group} failed ({reason})") for d in GROUPS[group]]


async def validate_idea(
    deps: Deps,
    idea: dict[str, Any],
    profile: dict[str, Any],
    run_id: str,
    evidence: list[dict[str, Any]] | None = None,
    only: str | None = None,
) -> dict[str, Any]:
    run = Run(deps, idea, profile, run_id, evidence)
    jobs = run.scorers()
    groups = [g for g, dims in GROUPS.items() if only is None or only in dims]
    results = await asyncio.gather(*(guarded(run, g, jobs[g]) for g in groups))  # the four scorers run in parallel
    scores = {s["dimension"]: s for group in results for s in group}
    ordered = [scores[d] for d in DIMENSIONS if d in scores and (only is None or d == only)]
    cards = list(run.cards_used.values())
    feasibility = fx.feasibility_features(idea, profile)
    risk = fx.risk_features(idea, [])
    return {
        "scores": ordered,
        "gate_inputs": {
            "n_sources": len(fx.independent_sources(cards)),
            "n_platforms": len(fx.platforms(cards)),
            "estimated_effort_hours": feasibility["estimated_effort_hours"],
            "risk_blockers": risk["blockers"],
            "duplicate_products": fx.duplicate_products(idea, cards),
        },
        "features": {s["dimension"]: s["features"] for s in ordered},
    }
