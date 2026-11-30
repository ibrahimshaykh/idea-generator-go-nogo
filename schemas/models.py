"""FROZEN contracts (Pydantic v2). Field names follow Guide 2.1-2.3 exactly. OWNER: JOINT.

Services vendor `schemas/` into their image at build time (build context = repo root,
`COPY schemas/ ./schemas/`) so there is exactly one definition of every contract.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

DIMENSIONS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
FLOOR_DIMENSIONS = DIMENSIONS[:5]  # `learning` is EXEMPT from the floor (Description 5.3)
GATES = ("evidence", "feasibility", "risk", "duplicate")  # evaluation order is fixed


class Dimension(str, Enum):
    demand_pain = "demand_pain"
    competition = "competition"
    differentiation = "differentiation"
    feasibility = "feasibility"
    risk = "risk"
    learning = "learning"


class VerdictValue(str, Enum):
    """BORDERLINE IS NOT A MEMBER. It is a stability value (see Stability)."""

    GO = "GO"
    PIVOT = "PIVOT"
    NO_GO = "NO-GO"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class Stability(str, Enum):
    STABLE = "STABLE"
    BORDERLINE = "BORDERLINE"


class GateResult(str, Enum):
    passed = "pass"
    failed = "fail"
    skipped = "skipped"  # an earlier gate already decided the verdict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Score = Annotated[float, Field(ge=0.0, le=5.0)]
Unit = Annotated[float, Field(ge=0.0, le=1.0)]


class IdeaCard(Strict):
    id: str = Field(pattern=r"^card_[0-9a-f]{4,64}$")
    name: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=500)
    problem: str = ""
    customer: str = ""
    niche_tags: list[str] = Field(default_factory=list)
    stage: str = "unknown"  # launched | seed | ... | unknown
    funding_usd: int | None = Field(default=None, ge=0)
    source: str  # hackernews | github | producthunt | reddit | yc
    url: str = Field(pattern=r"^https?://")
    published_at: date | None = None
    fetched_at: date
    text: str  # cleaned text used for embeddings (already sanitised by M5)


class StudentProfile(Strict):
    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(gt=0, le=168)
    weeks_available: float = Field(gt=0, le=104)
    team_size: int = Field(ge=1, le=20)
    compute: Literal["laptop", "free_gpu", "paid"]
    goal: Literal["startup", "portfolio", "course_project"]
    interests: list[str] = Field(default_factory=list)

    @property
    def available_hours(self) -> float:
        """hours_per_week * weeks_available * team_size (feasibility gate budget)."""
        return self.hours_per_week * self.weeks_available * self.team_size


class EvidenceItem(Strict):
    evidence_id: str = Field(pattern=r"^card_[0-9a-f]{4,64}#c\d+$")  # chunk id ALWAYS embeds the card id
    card_id: str = Field(pattern=r"^card_[0-9a-f]{4,64}$")
    quote: str
    source: str
    url: str = Field(pattern=r"^https?://")
    retrieved_at: datetime

    @model_validator(mode="after")
    def _card_prefix(self) -> EvidenceItem:
        if self.evidence_id.split("#")[0] != self.card_id:
            raise ValueError("evidence_id must start with its card_id (no chunk may lose its card id)")
        return self


class DimensionScore(Strict):
    dimension: Dimension
    score: Score | None  # None only when abstained
    confidence: Unit
    evidence_ids: list[str] = Field(default_factory=list)
    features: dict[str, float | int | str | bool | None] = Field(default_factory=dict)
    reason: str
    rubric_version: str = Field(pattern=r"^[a-z_]+@v\d+$")
    model: str  # scorer-lora@v2 | hosted@<model-id> | base@<model-id>
    abstained: bool = False

    @model_validator(mode="after")
    def _evidence_rule(self) -> DimensionScore:
        if self.abstained:
            if self.score is not None:
                raise ValueError("an abstaining scorer must not give a score")
        else:
            if self.score is None:
                raise ValueError("score required unless abstained")
            if not self.evidence_ids:
                raise ValueError("a scorer that cannot cite evidence ids MUST abstain (never guess)")
        return self


class Gates(Strict):
    evidence: GateResult
    feasibility: GateResult
    risk: GateResult
    duplicate: GateResult


class Sensitivity(Strict):
    runs: int  # EXACTLY 14 on the scored path (6 weights x 2 + least-confident score x 2); 0 if decided before scoring
    flipped: int = Field(ge=0)
    flips: list[dict[str, str | float]] = Field(default_factory=list)  # what flips it, shown on the card

    @model_validator(mode="after")
    def _runs(self) -> Sensitivity:
        if self.runs not in (0, 14):
            raise ValueError("sensitivity.runs must be exactly 14 (or 0 when decided before scoring)")
        if self.flipped > self.runs:
            raise ValueError("flipped cannot exceed runs")
        return self


class WhatWouldMakeGo(Strict):
    change: str
    new_score: float
    new_verdict: VerdictValue


class Thresholds(Strict):
    T_go: float = 70
    T_no: float = 50
    floor: float = 1.5


class Weights(Strict):
    demand_pain: float
    competition: float
    differentiation: float
    feasibility: float
    risk: float
    learning: float

    @model_validator(mode="after")
    def _sum100(self) -> Weights:
        total = sum(getattr(self, d) for d in DIMENSIONS)
        if abs(total - 100) > 1e-9:
            raise ValueError(f"weights must sum to 100 (got {total})")
        return self


class Versions(Strict):
    engine: str  # m11@v1
    rubrics: str  # r5
    profile_weights: str  # w2


class Verdict(Strict):
    idea_id: str
    version: int = Field(ge=1)
    run_id: str
    verdict: VerdictValue  # NEVER "BORDERLINE"
    stability: Stability
    score: float | None  # 0-100; None when decided by a gate before scoring
    confidence: float | None
    gates: Gates
    gate_detail: dict[str, str] = Field(default_factory=dict)  # what was missing / hours gap / blocker / product
    weights: Weights
    thresholds: Thresholds
    scores: list[DimensionScore]
    weakest_dimension: Dimension | None = None
    what_would_make_go: list[WhatWouldMakeGo] = Field(default_factory=list)
    sensitivity: Sensitivity
    versions: Versions

    @model_validator(mode="after")
    def _six(self) -> Verdict:
        if sorted(s.dimension.value for s in self.scores) != sorted(DIMENSIONS):
            raise ValueError("scores must contain exactly the six dimensions once each")
        return self


class TraceRecord(Strict):
    run_id: str
    step_id: int = Field(ge=0)
    parent_step: int | None = None
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None = None
    input: str
    output: str
    tokens_in: int = Field(ge=0, default=0)
    tokens_out: int = Field(ge=0, default=0)
    cost_usd: float = Field(ge=0, default=0.0)
    latency_ms: int = Field(ge=0, default=0)
    retries: int = Field(ge=0, default=0)
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: datetime


class ErrorEnvelope(Strict):
    error: dict[str, str | int | dict | list | None]  # {code, message, request_id, details}
