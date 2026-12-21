from types import SimpleNamespace

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration


async def test_wallet_balance_cannot_go_negative(
    owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    with pytest.raises(IntegrityError):
        async with owner_engine.begin() as c:
            await c.execute(
                text("UPDATE wallets SET balance_cents = -1 WHERE id = :id"),
                {"id": user_with_wallet.wallet_id},
            )


async def test_new_wallet_starts_at_zero(
    owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    async with owner_engine.connect() as c:
        balance = (
            await c.execute(
                text("SELECT balance_cents FROM wallets WHERE id = :id"),
                {"id": user_with_wallet.wallet_id},
            )
        ).scalar_one()
    assert balance == 0


@pytest.mark.parametrize(
    "sql", ["UPDATE ledger_entries SET amount_cents = 1", "DELETE FROM ledger_entries"]
)
async def test_app_role_cannot_rewrite_the_ledger(app_engine: AsyncEngine, sql: str) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        async with app_engine.begin() as c:
            await c.execute(text(sql))


async def test_app_role_can_insert_ledger_entries(
    app_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    async with app_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO ledger_entries (wallet_id, type, amount_cents)"
                " VALUES (:w, 'deposit', 100)"
            ),
            {"w": user_with_wallet.wallet_id},
        )


async def test_migrations_are_at_head(owner_engine: AsyncEngine) -> None:
    async with owner_engine.connect() as c:
        version = (await c.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
    assert version == ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()


async def test_idempotency_keys_are_unique_per_user(
    owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    sql = text(
        "INSERT INTO idempotency_keys"
        " (user_id, key, fingerprint, status, lease_id, locked_until, expires_at)"
        " VALUES (:u, 'key-00000001', 'f', 'processing', gen_random_uuid(), now(), now())"
    )
    async with owner_engine.begin() as c:
        await c.execute(sql, {"u": user_with_wallet.user_id})
    with pytest.raises(IntegrityError):
        async with owner_engine.begin() as c:
            await c.execute(sql, {"u": user_with_wallet.user_id})


async def test_app_role_can_delete_idempotency_keys(app_engine: AsyncEngine) -> None:
    async with app_engine.begin() as c:
        await c.execute(text("DELETE FROM idempotency_keys"))


async def test_transfers_require_a_business_date(
    owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    with pytest.raises(IntegrityError):
        async with owner_engine.begin() as c:
            await c.execute(
                text(
                    "INSERT INTO transfers (from_wallet_id, to_wallet_id, amount_cents, status)"
                    " VALUES (:w, :w, 1, 'completed')"
                ),
                {"w": user_with_wallet.wallet_id},
            )
