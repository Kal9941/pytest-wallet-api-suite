"""The contract with the wallet. No name, e-mail, key or id: only the facts the rules need."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AssessmentIn(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    amount_cents: int = Field(ge=1)
    account_age_seconds: int = Field(ge=0)
    first_transfer_to_recipient: bool


class AssessmentOut(BaseModel):
    decision: Literal["approved", "denied"]
    reasons: list[str]


class ProblemError(BaseModel):
    loc: list[str | int]
    msg: str


class Problem(BaseModel):
    """RFC 9457 problem details, the body of a 422."""

    type: str
    title: str
    status: int
    detail: str
    code: str
    errors: list[ProblemError]
