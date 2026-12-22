"""Application settings, read from the environment (or a local .env file)."""

from functools import lru_cache

from pydantic import Field, SecretStr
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
    lookup_rate_limit: int = 30
    lookup_rate_window_seconds: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
