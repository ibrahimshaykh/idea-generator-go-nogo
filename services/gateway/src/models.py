from typing import Annotated, Literal

from pydantic import Field, SecretStr

from schemas.models import Dimension, Strict

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")]
Email = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)]


class Credentials(Strict):
    email: Email
    password: SecretStr = Field(min_length=10, max_length=128)


class Discover(Strict):
    niche: str | None = Field(default=None, min_length=1, max_length=80)
    max_ideas: int = Field(default=5, ge=1, le=10)


class Validate(Strict):
    idea_text: str = Field(min_length=20, max_length=4000)
    idea_id: Identifier | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)


class Answer(Strict):
    question_id: Identifier
    answer: str = Field(min_length=1, max_length=4000)


class Approval(Strict):
    approval_id: Identifier
    decision: Literal["approved", "declined"]


class Challenge(Strict):
    claim_id: str = Field(min_length=1, max_length=200)
    dimension: Dimension
    text: str = Field(min_length=1, max_length=4000)


class Change(Strict):
    dimension: Dimension
    new_score: float = Field(ge=0, le=5)


class WhatIf(Strict):
    change_index: int | None = Field(default=None, ge=0)
    apply: Change | None = None
