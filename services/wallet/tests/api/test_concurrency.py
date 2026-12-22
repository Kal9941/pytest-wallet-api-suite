"""Real parallel requests against the real database: invariants, never who won."""

import asyncio
from collections import Counter

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import balance, bearer, deposit, idem, transfer, user

pytestmark = [pytest.mark.api, pytest.mark.concurrency]

REPLAYED = "Idempotent-Replayed"


def _outcomes(responses: list[Response]) -> Counter[str]:
    """``201``, ``201-replayed`` or the error code of each response."""
    out: Counter[str] = Counter()
    for r in responses:
        if r.status_code == 201:
            out["201-replayed" if REPLAYED in r.headers else "201"] += 1
        else:
            out[r.json()["code"]] += 1
    return out


async def test_parallel_retries_of_one_key_move_money_once(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 10_000)
    responses = await asyncio.gather(
        *(transfer(client, a.token, b.email, 100, key="same-key-1") for _ in range(20))
    )
    outcomes = _outcomes(list(responses))
    assert outcomes["201"] == 1
    assert set(outcomes) <= {"201", "201-replayed", "idempotency_in_progress"}
    assert await balance(client, a.token) == 9_900
    assert await balance(client, b.token) == 100


async def test_parallel_overdraft_never_goes_negative(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    responses = await asyncio.gather(*(transfer(client, a.token, b.email, 100) for _ in range(20)))
    assert _outcomes(list(responses)) == Counter({"201": 10, "insufficient_funds": 10})
    assert await balance(client, a.token) == 0
    assert await balance(client, b.token) == 1_000


async def test_crossed_transfers_never_deadlock(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 10_000)
    await deposit(client, b.token, 10_000)
    responses = await asyncio.gather(
        *(
            transfer(client, a.token, b.email, 100)
            if i % 2 == 0
            else transfer(client, b.token, a.email, 100)
            for i in range(50)
        )
    )
    assert _outcomes(list(responses)) == Counter({"201": 50})
    assert await balance(client, a.token) + await balance(client, b.token) == 20_000


async def test_parallel_transfers_respect_the_daily_limit(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000_000)
    responses = await asyncio.gather(
        *(transfer(client, a.token, b.email, 100_000) for _ in range(10))
    )
    assert _outcomes(list(responses)) == Counter({"201": 5, "daily_limit_exceeded": 5})
    assert await balance(client, b.token) == 500_000


async def test_parallel_deposits_with_distinct_keys_all_land(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    u = await user(client)
    responses = await asyncio.gather(
        *(
            client.post(
                "/v1/wallet/deposits",
                json={"amount_cents": 100},
                headers={**bearer(u.token), **idem()},
            )
            for _ in range(20)
        )
    )
    assert _outcomes(list(responses)) == Counter({"201": 20})
    assert await balance(client, u.token) == 2_000
    async with owner_engine.connect() as c:
        rows = (
            await c.execute(text("SELECT count(*) FROM ledger_entries WHERE type = 'deposit'"))
        ).scalar_one()
    assert rows == 20
