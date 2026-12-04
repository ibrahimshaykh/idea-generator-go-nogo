from typing import Annotated, Literal

from pydantic import Field, JsonValue

from schemas.models import EvidenceItem, Strict, Verdict

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")]
Email = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)]
IdeaText = Annotated[str, Field(min_length=1, max_length=8000)]


class UserCreate(Strict):
    email: Email
    password_hash: str = Field(pattern=r"^\$(?:argon2id|2[aby])\$", min_length=32, max_length=512)


class IdeaCreate(Strict):
    user_id: Identifier
    title: str = Field(min_length=1, max_length=200)
    text: IdeaText
    source: Literal["own", "generated"] = "own"


class IdeaVersionCreate(Strict):
    user_id: Identifier
    text: IdeaText
    reuse_unchanged: bool = False


class VerdictCard(Verdict):
    evidence: list[EvidenceItem] = Field(default_factory=list)


class VerdictWrite(Strict):
    user_id: Identifier
    card: VerdictCard


class Approval(Strict):
    run_id: Identifier
    action: str = Field(min_length=1, max_length=200)
    decision: Literal["pending", "approved", "declined"]
    cost_usd: float | None = Field(default=None, ge=0, lt=1_000_000)


class CacheWrite(Strict):
    value: JsonValue
    ttl_s: int = Field(ge=1, le=604800)
