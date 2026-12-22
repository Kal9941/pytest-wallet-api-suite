import pytest

from wallet.core.config import Settings


@pytest.fixture
def settings_stub() -> Settings:
    url = "postgresql+asyncpg://a:b@h/db"
    return Settings(
        database_url=url,
        migrations_database_url=url,
        jwt_secret="s" * 32,
        antifraud_url="http://antifraud.invalid",
    )
