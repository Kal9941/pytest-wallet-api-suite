"""Shared fixtures: one PostgreSQL 17 container per session, migrated once.

The app connects as the restricted role ``wallet_app``; migrations and cleanup run as the owner.
"""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from hypothesis import HealthCheck
from hypothesis import settings as hypothesis_settings
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from testcontainers.community.postgres import PostgresContainer

from tests.fakes import FakeAntifraud
from wallet.core.config import Settings
from wallet.main import create_app

ROOT = Path(__file__).resolve().parent.parent
OWNER, OWNER_PASSWORD, DB = "wallet", "wallet-owner-test", "wallet"
APP_PASSWORD = "wallet-app-test"
TABLES = (
    "users, keys, wallets, ledger_entries, transfers, refresh_tokens, idempotency_keys,"
    " rate_limits, quotes, conversions"
)

# Stateful runs hit the real database: no deadline; CI is bounded and derandomized.
_BASE = hypothesis_settings(
    deadline=None, suppress_health_check=[HealthCheck.too_slow], stateful_step_count=30
)
hypothesis_settings.register_profile("ci", _BASE, max_examples=25, derandomize=True)
hypothesis_settings.register_profile("dev", _BASE, max_examples=100)
hypothesis_settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


def _url(user: str, password: str, host: str, port: int) -> str:
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{DB}"


def new_container() -> PostgresContainer:
    return PostgresContainer(
        "postgres:17-alpine", username=OWNER, password=OWNER_PASSWORD, dbname=DB, driver=None
    ).with_volume_mapping(str(ROOT / "scripts" / "db"), "/scripts", "ro")


def prepare(container: PostgresContainer) -> Config:
    """Create the restricted app role in a started container; return its Alembic config."""
    code, out = container.exec(
        [
            "psql",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            OWNER,
            "-d",
            DB,
            "-v",
            f"app_password={APP_PASSWORD}",
            "-f",
            "/scripts/create_app_role.sql",
        ]
    )
    assert code == 0, out
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option(
        "sqlalchemy.url",
        _url(
            OWNER,
            OWNER_PASSWORD,
            container.get_container_host_ip(),
            int(container.get_exposed_port(5432)),
        ),
    )
    return cfg


@pytest.fixture(scope="session")
def postgres() -> Iterator[PostgresContainer]:
    with new_container() as container:
        command.upgrade(prepare(container), "head")
        yield container


@pytest.fixture(scope="session")
def settings(postgres: PostgresContainer) -> Settings:
    return settings_for(postgres)


def settings_for(container: PostgresContainer) -> Settings:
    host, port = container.get_container_host_ip(), int(container.get_exposed_port(5432))
    return Settings(
        database_url=_url("wallet_app", APP_PASSWORD, host, port),
        migrations_database_url=_url(OWNER, OWNER_PASSWORD, host, port),
        jwt_secret="t" * 32,
        # Never resolves: a test that forgets its fake fails closed.
        antifraud_url="http://antifraud.invalid",
    )


@pytest.fixture(scope="session")
def app(settings: Settings) -> FastAPI:
    return create_app(settings, antifraud=FakeAntifraud())


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture(scope="session")
async def owner_engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(settings.migrations_database_url)
    yield engine
    await engine.dispose()


@pytest.fixture(scope="session")
async def app_engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(settings.database_url)
    yield engine
    await engine.dispose()


async def clean(connection: AsyncConnection) -> None:
    """Back to what the migrations leave: the house has its wallets, and the first rates."""
    await connection.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    await connection.execute(
        text(
            "INSERT INTO wallets (user_id, currency, balance_cents)"
            " VALUES (NULL, 'BRL', NULL), (NULL, 'USD', NULL), (NULL, 'EUR', NULL)"
        )
    )
    await connection.execute(text("DELETE FROM fx_rates WHERE valid_from > '2026-01-01 00:00+00'"))


@pytest.fixture
async def clean_db(owner_engine: AsyncEngine) -> AsyncIterator[None]:
    """Used autouse by DB test packages: no test sees another test's data."""
    yield
    async with owner_engine.begin() as c:
        await clean(c)


@pytest.fixture
async def user_with_wallet(owner_engine: AsyncEngine) -> SimpleNamespace:
    async with owner_engine.begin() as c:
        user_id = (
            await c.execute(
                text(
                    "INSERT INTO users (name, email, password_hash)"
                    " VALUES ('Kal', 'kal@example.com', 'x') RETURNING id"
                )
            )
        ).scalar_one()
        wallet_id = (
            await c.execute(
                text("INSERT INTO wallets (user_id) VALUES (:u) RETURNING id"), {"u": user_id}
            )
        ).scalar_one()
    return SimpleNamespace(user_id=user_id, wallet_id=wallet_id)
