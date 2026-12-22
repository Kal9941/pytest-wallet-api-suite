from typing import Any

import pytest

from wallet.core.config import Settings
from wallet.main import create_app

pytestmark = pytest.mark.unit

DB_URL = "postgresql+asyncpg://a:b@h/db"
SECRET = "x" * 32
VALID: dict[str, Any] = {
    "database_url": DB_URL,
    "migrations_database_url": DB_URL,
    "jwt_secret": SECRET,
    "antifraud_url": "http://antifraud.invalid",
}


def test_settings_read_env_and_keep_token_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("MIGRATIONS_DATABASE_URL", "postgresql+asyncpg://o:p@h/db")
    monkeypatch.setenv("JWT_SECRET", SECRET)
    monkeypatch.setenv("ANTIFRAUD_URL", "http://antifraud.invalid")
    s = Settings()
    assert s.access_token_ttl_seconds == 900
    assert s.refresh_token_ttl_seconds == 604_800
    assert s.antifraud_timeout_seconds == 2
    assert s.jwt_secret.get_secret_value() == SECRET
    assert SECRET not in repr(s)


def test_settings_reject_a_short_jwt_secret() -> None:
    with pytest.raises(ValueError, match="jwt_secret"):
        Settings(**{**VALID, "jwt_secret": "x" * 31})


def test_create_app_exposes_openapi_and_title() -> None:
    app = create_app(Settings(**VALID))
    assert app.title == "Wallet API"
    assert app.openapi_url == "/openapi.json"


def test_antifraud_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTIFRAUD_URL", raising=False)
    without = {k: v for k, v in VALID.items() if k != "antifraud_url"}
    with pytest.raises(ValueError, match="antifraud_url"):
        Settings(_env_file=None, **without)


@pytest.mark.parametrize("seconds", [0, -1, 30])
def test_antifraud_deadline_must_fit_inside_the_lease(seconds: float) -> None:
    """Zero would refuse every transfer; the 30 s lease would expire during the call."""
    with pytest.raises(ValueError, match="antifraud_timeout_seconds"):
        Settings(**VALID, antifraud_timeout_seconds=seconds)


def test_antifraud_deadline_just_below_the_lease_is_accepted() -> None:
    assert Settings(**VALID, antifraud_timeout_seconds=29.9).antifraud_timeout_seconds == 29.9


@pytest.mark.parametrize("url", ["", "antifraud:8000", "ftp://antifraud"])
def test_antifraud_url_must_be_an_http_url(url: str) -> None:
    """Otherwise the app would start, look healthy and refuse every transfer."""
    with pytest.raises(ValueError, match="antifraud_url"):
        Settings(**{**VALID, "antifraud_url": url})
