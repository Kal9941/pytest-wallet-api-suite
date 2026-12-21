"""Auth request/response models."""

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from wallet.core.keys import normalize_alias, normalize_email
from wallet.schemas.text import NoNul, reject_nul

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), NoNul]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Alias = Annotated[str, StringConstraints(pattern=r"^[a-z0-9._]{3,30}$")]


class SignupIn(BaseModel):
    name: Name
    email: EmailStr
    password: Password
    alias: Alias | None = None

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, v: Any) -> Any:
        return normalize_email(reject_nul(v)) if isinstance(v, str) else v

    @field_validator("alias", mode="before")
    @classmethod
    def _alias(cls, v: Any) -> Any:
        return normalize_alias(v) if isinstance(v, str) else v


class KeyOut(BaseModel):
    type: Literal["email", "alias"]
    value: str


class UserOut(BaseModel):
    id: UUID
    name: str
    email: str
    keys: list[KeyOut]


class LoginIn(BaseModel):
    email: Annotated[str, Field(max_length=320), NoNul]
    password: Annotated[str, Field(max_length=128)]


class RefreshIn(BaseModel):
    refresh_token: Annotated[str, Field(min_length=1, max_length=200)]


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - OAuth token type, not a secret
    expires_in: int
