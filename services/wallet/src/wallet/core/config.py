"""Application settings, read from the environment (or a local .env file)."""

from functools import lru_cache
from typing import Self

from pydantic import Field, HttpUrl, SecretStr, TypeAdapter, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    migrations_database_url: str
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 604_800
    daily_transfer_limit_cents: int = 500_000
    idempotency_lease_seconds: int = 30
    idempotency_ttl_hours: int = 24
    login_rate_limit: int = 5
    login_rate_window_seconds: int = 900
    signup_rate_limit: int = 30
    signup_rate_window_seconds: int = 3600
    lookup_rate_limit: int = 30
    lookup_rate_window_seconds: int = 60
    quote_ttl_seconds: int = 60
    quote_rate_limit: int = 30
    quote_rate_window_seconds: int = 60
    antifraud_url: str
    antifraud_timeout_seconds: float = 2
    session_cookie_secure: bool = True  # false only where the UI is served over plain HTTP

    @field_validator("antifraud_url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        TypeAdapter(HttpUrl).validate_python(value)
        return value

    @model_validator(mode="after")
    def _deadline_inside_the_lease(self) -> Self:
        if not 0 < self.antifraud_timeout_seconds < self.idempotency_lease_seconds:
            raise ValueError(
                "antifraud_timeout_seconds must be above 0 and below idempotency_lease_seconds"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
