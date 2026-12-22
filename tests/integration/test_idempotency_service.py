from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from wallet.core.config import Settings
from wallet.repositories import wallets
from wallet.services.idempotency import (
    Replay,
    Reservation,
    complete,
    fingerprint,
    release,
    reserve,
)

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)


async def test_release_lets_the_same_key_run_again(
    app_engine: AsyncEngine, user_with_wallet: SimpleNamespace, settings: Settings
) -> None:
    sessions = async_sessionmaker(app_engine, expire_on_commit=False)
    args = {"user_id": user_with_wallet.user_id, "key": "crash-key-1", "fingerprint": "f"}
    async with sessions() as s:
        first = await reserve(s, **args, now=NOW, settings=settings)
    assert isinstance(first, Reservation)
    async with sessions() as s:
        await release(s, first)
    async with sessions() as s:
        again = await reserve(s, **args, now=NOW, settings=settings)
    assert isinstance(again, Reservation)
    assert not isinstance(again, Replay)


def test_fingerprint_ignores_key_order() -> None:
    assert fingerprint("POST", "/p", {"a": 1, "b": 2}) == fingerprint(
        "POST", "/p", {"b": 2, "a": 1}
    )


def test_fingerprint_depends_on_the_route() -> None:
    body = {"amount_cents": 100}
    assert fingerprint("POST", "/v1/transfers", body) != fingerprint(
        "POST", "/v1/wallet/deposits", body
    )


async def test_locked_wallet_shows_the_balance_committed_before_the_lock(
    app_engine: AsyncEngine, owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    sessions = async_sessionmaker(app_engine, expire_on_commit=False)
    async with sessions() as s:
        loaded = await wallets.get_by_user(s, user_with_wallet.user_id)  # held, like the service
        assert loaded is not None
        assert loaded.balance_cents == 0
        async with owner_engine.begin() as c:  # another transaction commits a new balance
            await c.execute(
                text("UPDATE wallets SET balance_cents = 700 WHERE id = :w"),
                {"w": user_with_wallet.wallet_id},
            )
        locked = await wallets.lock(s, [user_with_wallet.wallet_id])
        assert locked[user_with_wallet.wallet_id].balance_cents == 700


async def test_a_superseded_lease_cannot_complete_or_release(
    app_engine: AsyncEngine, user_with_wallet: SimpleNamespace, settings: Settings
) -> None:
    sessions = async_sessionmaker(app_engine, expire_on_commit=False)
    args = {"user_id": user_with_wallet.user_id, "key": "fence-key-1", "fingerprint": "f"}
    async with sessions() as s:
        first = await reserve(s, **args, now=NOW, settings=settings)
    async with sessions() as s:
        second = await reserve(s, **args, now=NOW + timedelta(seconds=31), settings=settings)
    assert isinstance(first, Reservation)
    assert isinstance(second, Reservation)
    async with sessions() as s:
        assert await complete(s, first, 201, {"stale": True}) is False
        await s.commit()
    async with sessions() as s:
        assert await release(s, first) is False
    async with sessions() as s:
        assert await complete(s, second, 201, {"fresh": True}) is True
        await s.commit()


async def test_only_a_missing_user_becomes_unauthorized(
    app_engine: AsyncEngine, user_with_wallet: SimpleNamespace, settings: Settings
) -> None:
    """Another constraint violation (here NOT NULL, 23502) is a bug, not a deleted user."""
    sessions = async_sessionmaker(app_engine, expire_on_commit=False)
    async with sessions() as s:
        with pytest.raises(IntegrityError):
            await reserve(
                s,
                user_id=user_with_wallet.user_id,
                key=None,  # type: ignore[arg-type]
                fingerprint="f",
                now=NOW,
                settings=settings,
            )
