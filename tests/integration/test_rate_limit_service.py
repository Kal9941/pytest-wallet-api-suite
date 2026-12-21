import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from wallet.api.errors import RateLimited
from wallet.services.rate_limit import Policy, clear, enforce

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)
WINDOW = timedelta(seconds=900)


async def hit(engine: AsyncEngine, limit: int, now: datetime = NOW) -> int | None:
    """One attempt in its own session; the Retry-After seconds when refused."""
    async with async_sessionmaker(engine)() as s:
        try:
            await enforce(s, "test:bucket", Policy(limit, WINDOW), now)
        except RateLimited as exc:
            return int(exc.headers["Retry-After"])
    return None


async def stored(engine: AsyncEngine) -> tuple[int, datetime] | None:
    async with engine.connect() as c:
        row = (await c.execute(text("SELECT count, window_start FROM rate_limits"))).one_or_none()
    return None if row is None else (row[0], row[1])


async def test_parallel_hits_are_all_counted(app_engine: AsyncEngine) -> None:
    outcomes = await asyncio.gather(*(hit(app_engine, 20) for _ in range(20)))
    assert outcomes == [None] * 20
    assert await stored(app_engine) == (20, NOW)


async def test_parallel_hits_never_exceed_the_limit(app_engine: AsyncEngine) -> None:
    outcomes = await asyncio.gather(*(hit(app_engine, 5) for _ in range(20)))
    assert outcomes.count(None) == 5
    assert outcomes.count(900) == 15


async def test_refused_hits_do_not_extend_the_window(app_engine: AsyncEngine) -> None:
    assert await hit(app_engine, 1) is None
    assert await hit(app_engine, 1, NOW + timedelta(seconds=899)) == 1
    later = NOW + timedelta(seconds=900)
    assert await hit(app_engine, 1, later) is None
    assert await stored(app_engine) == (1, later)


async def test_clear_commits_with_the_caller(app_engine: AsyncEngine) -> None:
    await hit(app_engine, 1)
    async with async_sessionmaker(app_engine)() as s:
        await clear(s, "test:bucket")
        await s.rollback()
    assert await stored(app_engine) == (1, NOW)
    async with async_sessionmaker(app_engine)() as s:
        await clear(s, "test:bucket")
        await s.commit()
    assert await stored(app_engine) is None
