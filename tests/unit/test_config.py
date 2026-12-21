import pytest

from wallet.core.config import Settings
from wallet.main import create_app

pytestmark = pytest.mark.unit

DB_URL = "postgresql+asyncpg://a:b@h/db"
SECRET = "x" * 32


def test_settings_read_env_and_keep_token_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", DB_URL)
    monkeypatch.setenv("MIGRATIONS_DATABASE_URL", "postgresql+asyncpg://o:p@h/db")
    monkeypatch.setenv("JWT_SECRET", SECRET)
    s = Settings()
    assert s.access_token_ttl_seconds == 900
    assert s.refresh_token_ttl_seconds == 604_800
    assert s.jwt_secret.get_secret_value() == SECRET
    assert SECRET not in repr(s)


def test_settings_reject_a_short_jwt_secret() -> None:
    with pytest.raises(ValueError, match="jwt_secret"):
        Settings(database_url=DB_URL, migrations_database_url=DB_URL, jwt_secret="x" * 31)


def test_create_app_exposes_openapi_and_title() -> None:
    app = create_app(
        Settings(database_url=DB_URL, migrations_database_url=DB_URL, jwt_secret=SECRET)
    )
    assert app.title == "Wallet API"
    assert app.openapi_url == "/openapi.json"
