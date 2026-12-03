from dataclasses import dataclass, field
from typing import Any

PATHS = {
    "validate": ("intake", "evidence", "scoring", "features", "verdict", "challenge", "stability", "card", "done"),
    "discover": ("request", "niches", "debate", "validate", "result", "done"),
    "whatif": ("intake", "scoring", "features", "verdict", "stability", "card", "done"),
}
TERMINAL = {"done", "failed", "stopped_budget"}
WAITING = {"awaiting_answer", "awaiting_approval"}
COST_UNIT = 1_000_000
COUNTERS = ("tokens", "pages", "steps", "cost_micro_usd")


def transition(kind: str, phase: str, event: str, rounds: int = 0) -> tuple[str, list[str]]:
    path = PATHS[kind]
    if phase in TERMINAL:
        raise ValueError(f"Cannot transition from {phase}")
    if event == "fail":
        return "failed", []
    if event == "budget":
        return "stopped_budget", []
    if kind == "validate":
        if phase == "intake" and event == "ask":
            return "awaiting_answer", []
        if phase == "awaiting_answer" and event == "answer":
            return "evidence", ["evidence"]
        if phase == "evidence" and event == "approval":
            return "awaiting_approval", []
        if phase == "awaiting_approval" and event in {"approve", "decline"}:
            return "evidence", ["evidence"]
    if kind == "discover" and phase == "debate" and event == "round":
        return ("failed", []) if rounds > 3 else ("debate", ["debate"])
    if event != "complete" or phase not in path[:-1]:
        raise ValueError(f"Invalid {kind} transition from {phase} on {event}")
    following = path[path.index(phase) + 1]
    return following, [] if following in TERMINAL else [following]


@dataclass
class Run:
    run_id: str
    user_id: str
    kind: str
    payload: dict[str, Any]
    phase: str = ""
    idea_id: str | None = None
    version: int | None = None
    parent_id: str | None = None
    result: dict | None = None
    pending_question: dict | None = None
    pending_approval: dict | None = None
    spent: dict[str, int] = field(default_factory=lambda: dict.fromkeys(COUNTERS, 0))
    context: dict[str, Any] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    traces: list[dict] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.phase:
            self.phase = PATHS[self.kind][0]

    @property
    def status(self) -> str:
        return self.phase if self.phase in TERMINAL | WAITING else "running"

    def public(self) -> dict:
        return {
            "run_id": self.run_id, "kind": "validate" if self.kind == "whatif" else self.kind, "status": self.status,
            "idea_id": self.idea_id, "version": self.version, "cost_usd": self.spent["cost_micro_usd"] / COST_UNIT,
            "spent": {key: self.spent[key] for key in ("tokens", "pages", "steps")},
            "cache_hit": self.context.get("cache_hit", False),
            "pending_question": self.pending_question, "pending_approval": self.pending_approval, "result": self.result,
        }
