"""M11 verdict engine: plain deterministic Python, Decimal arithmetic, ZERO model calls (harness/15).

Algorithm order is Figure 4: S0 validate -> S1 challenge penalty -> S2 gates G1-G4 -> S3 weighted score (/5) ->
S4 confidence (second INSUFFICIENT path) -> S5 decision -> S6 weakest -> S7 sensitivity (14 runs) -> S8 what-if.
The model never decides or adjusts the verdict; this module is the only writer of verdict/stability/score.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from typing import Any

from .config import DIMS, HUNDRED, ONE, ZERO, Config

FLOOR_DIMS = DIMS[:5]  # `learning` is EXEMPT from the floor
FIVE = Decimal(5)
CTX = Context(prec=28, rounding=ROUND_HALF_UP)
ENGINE_VERSION = "m11@v1"
MAX_WHATIF = 3

GO, PIVOT, NO_GO, INSUFFICIENT = "GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"
STABLE, BORDERLINE = "STABLE", "BORDERLINE"  # BORDERLINE is a stability value, never a verdict value


class EngineError(Exception):
    def __init__(self, code: str, message: str, status: int = 422, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details or {}


# ---------------------------------------------------------------- number helpers


def num(value: Any) -> Decimal:
    """Every incoming number goes through str() so binary float noise never enters the decision path."""
    return Decimal(str(value))


def quant(x: Decimal, places: int) -> Decimal:
    return x.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def out(x: Decimal, places: int) -> float:
    return float(quant(x, places) + ZERO)  # "+ ZERO" turns a negative zero into 0


def fmt1(x: Decimal) -> str:
    return str(quant(x, 1))


def clamp(x: Decimal, low: Decimal, high: Decimal) -> Decimal:
    return max(low, min(high, x))


def plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


# ---------------------------------------------------------------- pure rules


def weighted_score(weights: Sequence[Decimal], scores: dict[str, Decimal]) -> Decimal:
    """S3: sum(weight * score) / 5. Weights sum to 100 and scores are 0-5, so the result is 0..100. NEVER divide by 100."""
    return sum((w * scores[d] for w, d in zip(weights, DIMS)), ZERO) / FIVE


def confidence(confs: Sequence[Decimal], n_sources: int, cfg: Config) -> Decimal:
    """S4: 0.7 * mean(dimension confidence) + 0.3 * min(1, n_sources / 5)."""
    mean = sum(confs, ZERO) / Decimal(len(confs))
    coverage = min(ONE, Decimal(n_sources) / cfg.source_target)
    return cfg.conf_mean_weight * mean + cfg.conf_coverage_weight * coverage


def decide(score: Decimal, scores: dict[str, Decimal], cfg: Config) -> tuple[str, list[str]]:
    """S5. Compares UNROUNDED values. Floor applies to the first five dimensions only.

    A high score with a floor breach falls through to PIVOT (Figure 4), so PIVOT has two causes.
    """
    breaching = [d for d in FLOOR_DIMS if scores[d] < cfg.floor]
    if score >= cfg.t_go and not breaching:
        return GO, breaching
    if score >= cfg.t_no:
        return PIVOT, breaching
    return NO_GO, breaching


def weakest(scores: dict[str, Decimal], breaching: list[str]) -> str:
    """S6: lowest breaching dimension if there is a breach, else lowest of all six. Ties -> canonical order."""
    pool = breaching or list(DIMS)
    return min(pool, key=lambda d: (scores[d], DIMS.index(d)))


def perturbed_weights(weights: Sequence[Decimal], index: int, sign: int, delta: Decimal) -> list[Decimal]:
    """S7: w' = w * (1 +- delta); every OTHER weight is scaled by (100 - w') / (100 - w) so the total stays 100.

    The displaced weight is redistributed IN PROPORTION, never in equal shares.
    """
    old = weights[index]
    new = old * (ONE + sign * delta)
    factor = (HUNDRED - new) / (HUNDRED - old)
    return [new if i == index else w * factor for i, w in enumerate(weights)]


# ---------------------------------------------------------------- scored path (S3 + S5 + S7)


def _run(weights: Sequence[Decimal], scores: dict[str, Decimal], has_duplicates: bool, cfg: Config) -> tuple[str, Decimal]:
    """Re-evaluate one perturbed run: G4 (the least-confident score may be differentiation), S3, S5."""
    score = weighted_score(weights, scores)
    if has_duplicates and scores["differentiation"] < cfg.duplicate_differentiation_min:
        return NO_GO, score
    return decide(score, scores, cfg)[0], score


def _sensitivity(
    base_verdict: str,
    weights: Sequence[Decimal],
    scores: dict[str, Decimal],
    confs: dict[str, Decimal],
    has_duplicates: bool,
    cfg: Config,
) -> dict[str, Any]:
    runs: list[tuple[str, str, str, str, Decimal]] = []  # kind, dimension, change, verdict, score
    pct = f"{(cfg.weight_delta * HUNDRED).normalize():f}%"
    for index, dim in enumerate(DIMS):
        for sign in (1, -1):
            verdict, score = _run(perturbed_weights(weights, index, sign, cfg.weight_delta), scores, has_duplicates, cfg)
            runs.append(("weight", dim, ("+" if sign > 0 else "-") + pct, verdict, score))
    least = min(DIMS, key=lambda d: (confs[d], DIMS.index(d)))  # least-confident score; ties -> canonical order
    step = f"{cfg.score_delta.normalize():f}"
    for sign in (1, -1):
        shifted = dict(scores)
        shifted[least] = clamp(scores[least] + sign * cfg.score_delta, ZERO, FIVE)
        verdict, score = _run(weights, shifted, has_duplicates, cfg)
        runs.append(("score", least, ("+" if sign > 0 else "-") + step, verdict, score))
    assert len(runs) == 14, "sensitivity must be exactly 14 runs"
    flips = [{"kind": k, "dimension": d, "change": c, "verdict": v, "score": out(s, 2)} for k, d, c, v, s in runs if v != base_verdict]
    return {"runs": len(runs), "flipped": len(flips), "flips": flips}


def _scored(
    weights: Sequence[Decimal], scores: dict[str, Decimal], confs: dict[str, Decimal], has_duplicates: bool, cfg: Config
) -> dict[str, Any]:
    score = weighted_score(weights, scores)
    verdict, breaching = decide(score, scores, cfg)
    sens = _sensitivity(verdict, weights, scores, confs, has_duplicates, cfg)
    return {
        "verdict": verdict,
        "score": score,
        "breaching": breaching,
        "sensitivity": sens,
        "stability": BORDERLINE if sens["flipped"] > 0 else STABLE,
    }


def _what_would_make_go(
    weights: Sequence[Decimal], scores: dict[str, Decimal], confs: dict[str, Decimal], has_duplicates: bool, cfg: Config
) -> list[dict[str, Any]]:
    """S8: raise ONE dimension by whole points (capped at 5.0), full engine re-run each time; keep stable GO only."""
    found: list[tuple[int, Decimal, int, dict[str, Any]]] = []
    for index, dim in enumerate(DIMS):
        current = scores[dim]
        if current >= FIVE:
            continue
        points = 0
        while True:
            points += 1
            raised = min(FIVE, current + points)
            trial = dict(scores)
            trial[dim] = raised
            result = _scored(weights, trial, confs, has_duplicates, cfg)
            if result["verdict"] == GO and result["stability"] == STABLE:
                found.append(
                    (
                        points,
                        current,
                        index,
                        {
                            "change": f"Raise {dim} from {fmt1(current)} to {fmt1(raised)}",
                            "new_score": out(result["score"], 2),
                            "new_verdict": GO,
                        },
                    )
                )
            if raised >= FIVE:
                break
    found.sort(key=lambda t: (t[0], t[1], t[2]))
    return [t[3] for t in found[:MAX_WHATIF]]


# ---------------------------------------------------------------- input validation (S0)


def check_scores(scores: Sequence[dict[str, Any]]) -> None:
    dims = [str(s.get("dimension")) for s in scores]
    if sorted(dims) != sorted(DIMS):
        raise EngineError("DIMENSIONS_INCOMPLETE", f"need exactly the six dimensions once each; got {dims}", details={"got": dims})
    for s in scores:
        if not s.get("abstained") and (s.get("score") is None or not s.get("evidence_ids")):
            raise EngineError(
                "EVIDENCE_REQUIRED",
                f"dimension '{s['dimension']}' has no evidence ids: a scorer that cannot cite evidence must abstain",
                details={"dimension": str(s["dimension"])},
            )


# ---------------------------------------------------------------- public entry point


def evaluate(body: dict[str, Any], cfg: Config, apply: tuple[str, Decimal] | None = None) -> dict[str, Any]:
    """Run the full algorithm and return a Verdict-shaped dict. `apply` overrides one post-penalty score (what-if)."""
    with localcontext(CTX):
        return _evaluate(body, cfg, apply)


def _evaluate(body: dict[str, Any], cfg: Config, apply: tuple[str, Decimal] | None) -> dict[str, Any]:
    scores_in: list[dict[str, Any]] = list(body["scores"])
    check_scores(scores_in)
    by_dim = {str(s["dimension"]): s for s in scores_in}
    profile, gi = body["profile"], body["gate_inputs"]
    goal = str(profile["goal"])
    if goal not in cfg.presets:
        raise EngineError("WEIGHTS_INVALID", f"no weight preset for goal '{goal}'")
    weights = cfg.presets[goal]

    # S1 challenge penalty (before gates, on scores that exist)
    accepted = {d: 0 for d in DIMS}
    for objection in body.get("objections", []):
        if objection.get("accepted") is True:
            accepted[str(objection["dimension"])] += 1
    sc: dict[str, Decimal | None] = {}
    cf: dict[str, Decimal] = {}
    for d in DIMS:
        raw = by_dim[d]
        n = accepted[d]
        confidence_in = num(raw["confidence"])
        if raw.get("abstained") or raw.get("score") is None:
            sc[d], cf[d] = None, confidence_in
        else:
            sc[d] = clamp(num(raw["score"]) - min(cfg.score_penalty_cap, cfg.score_penalty * n), ZERO, FIVE)
            cf[d] = clamp(confidence_in - cfg.confidence_penalty * n, ZERO, ONE)
    if apply is not None:
        dim, value = apply
        if sc[dim] is None:
            raise EngineError("WHATIF_INVALID", f"cannot apply a what-if to abstained dimension '{dim}'")
        sc[dim] = clamp(value, ZERO, FIVE)
    abstained = [d for d in DIMS if sc[d] is None]

    n_sources, n_platforms = int(gi["n_sources"]), int(gi["n_platforms"])
    effort = num(gi["estimated_effort_hours"])
    available = num(profile["hours_per_week"]) * num(profile["weeks_available"]) * num(profile["team_size"])
    blockers = [str(b) for b in gi.get("risk_blockers", [])]
    duplicates = [str(p["name"]) for p in gi.get("duplicate_products", [])]

    def envelope(
        verdict: str,
        gates: dict[str, str],
        detail: dict[str, str],
        score: Decimal | None,
        conf: Decimal | None,
        stability: str,
        sensitivity: dict[str, Any],
        weakest_dim: str | None,
        wwmg: list[dict[str, Any]],
        final: dict[str, Decimal] | None,
    ) -> dict[str, Any]:
        shown = final or {d: s for d, s in sc.items() if s is not None}
        out_scores = []
        for d in DIMS:
            raw = by_dim[d]
            features = dict(raw.get("features") or {})
            if accepted[d]:
                features["challenge_accepted"] = accepted[d]
            out_scores.append(
                {
                    "dimension": d,
                    "score": out(shown[d], 4) if d in shown else None,
                    "confidence": out(cf[d], 4),
                    "evidence_ids": list(raw.get("evidence_ids") or []),
                    "features": features,
                    "reason": raw["reason"],
                    "rubric_version": raw["rubric_version"],
                    "model": raw["model"],
                    "abstained": d not in shown,
                }
            )
        return {
            "idea_id": body["idea_id"],
            "version": body["version"],
            "run_id": body["run_id"],
            "verdict": verdict,
            "stability": stability,
            "score": None if score is None else out(score, 2),
            "confidence": None if conf is None else out(conf, 4),
            "gates": gates,
            "gate_detail": detail,
            "weights": {d: out(w, 4) for d, w in zip(DIMS, weights)},
            "thresholds": {"T_go": float(cfg.t_go), "T_no": float(cfg.t_no), "floor": float(cfg.floor)},
            "scores": out_scores,
            "weakest_dimension": weakest_dim,
            "what_would_make_go": wwmg,
            "sensitivity": sensitivity,
            "versions": {"engine": ENGINE_VERSION, "rubrics": cfg.rubric_set, "profile_weights": cfg.weights_version},
        }

    # S2 gates, in THIS order; the first failure decides and the rest are reported "skipped"
    gate_names = ("evidence", "feasibility", "risk", "duplicate")
    failed: tuple[str, str, str] | None = None  # gate, verdict, detail
    if n_sources < 3 or n_platforms < 2 or abstained:
        text = f"need >=3 independent sources on >=2 platforms; found {plural(n_sources, 'source')} on {plural(n_platforms, 'platform')}"
        if abstained:
            text += f"; abstained: {', '.join(abstained)}"
        failed = ("evidence", INSUFFICIENT, text)
    elif effort > available:
        failed = (
            "feasibility",
            NO_GO,
            f"needs {fmt1(effort)} h, student has {fmt1(available)} h (hours gap {fmt1(effort - available)} h)",
        )
    elif blockers:
        failed = ("risk", NO_GO, ";".join(blockers))
    elif duplicates and sc["differentiation"] is not None and sc["differentiation"] < cfg.duplicate_differentiation_min:
        failed = ("duplicate", NO_GO, ";".join(duplicates))
    if failed is not None:
        gate, verdict, text = failed
        position = gate_names.index(gate)
        gates = {g: ("pass" if i < position else "fail" if i == position else "skipped") for i, g in enumerate(gate_names)}
        return envelope(verdict, gates, {gate: text}, None, None, STABLE, {"runs": 0, "flipped": 0, "flips": []}, None, [], None)

    final = {d: s for d, s in sc.items() if s is not None}
    all_pass = {g: "pass" for g in gate_names}
    score = weighted_score(weights, final)  # S3
    conf = confidence([cf[d] for d in DIMS], n_sources, cfg)  # S4
    if conf < cfg.confidence_min:  # second INSUFFICIENT path: after S3, before the T_go comparison; exactly 0.5 passes
        low = {
            "confidence": f"confidence {quant(conf, 4)} is below the minimum {cfg.confidence_min} "
            f"(mean dimension confidence and {plural(n_sources, 'source')})"
        }
        return envelope(INSUFFICIENT, all_pass, low, score, conf, STABLE, {"runs": 0, "flipped": 0, "flips": []}, None, [], final)

    result = _scored(weights, final, cf, bool(duplicates), cfg)  # S5 + S7
    verdict, breaching = result["verdict"], result["breaching"]
    weakest_dim = weakest(final, breaching)
    detail: dict[str, str] = {}
    wwmg: list[dict[str, Any]] = []
    if verdict != GO or result["stability"] == BORDERLINE:  # S8
        wwmg = _what_would_make_go(weights, final, cf, bool(duplicates), cfg)
        if not wwmg:
            detail["what_would_make_go"] = "no single-dimension change reaches a stable GO"
    return envelope(verdict, all_pass, detail, score, conf, result["stability"], result["sensitivity"], weakest_dim, wwmg, final)
