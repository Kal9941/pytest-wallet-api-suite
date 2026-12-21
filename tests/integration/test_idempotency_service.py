from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from wallet.core.config import Settings
from wallet.services.idempotency import Replay, fingerprint, release, reserve

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)


async def test_release_lets_the_same_key_run_again(
    app_engine: AsyncEngine, user_with_wallet: SimpleNamespace, settings: Settings
) -> None:
    sessions = async_sessionmaker(app_engine, expire_on_commit=False)
    args = {"user_id": user_with_wallet.user_id, "key": "crash-key-1", "fingerprint": "f"}
    async with sessions() as s:
        first = await reserve(s, **args, now=NOW, settings=settings)
    assert isinstance(first, UUID)
    async with sessions() as s:
        await release(s, first)
    async with sessions() as s:
        again = await reserve(s, **args, now=NOW, settings=settings)
    assert isinstance(again, UUID)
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
