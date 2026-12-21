from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from tests.factories import balance, deposit, transfer, user
from tests.fakes import FakeClock

pytestmark = pytest.mark.api

LIMIT = 500_000


async def _funded(client: AsyncClient) -> SimpleNamespace:
    u = await user(client)
    for _ in range(3):
        await deposit(client, u.token, 1_000_000)
    return u


async def test_transfers_up_to_exactly_the_limit_are_allowed(client: AsyncClient) -> None:
    a, b = await _funded(client), await user(client)
    assert (await transfer(client, a.token, b.email, 300_000)).status_code == 201
    assert (await transfer(client, a.token, b.email, 200_000)).status_code == 201
    assert await balance(client, b.token) == LIMIT


async def test_one_cent_over_the_limit_is_refused(client: AsyncClient) -> None:
    a, b = await _funded(client), await user(client)
    assert (await transfer(client, a.token, b.email, LIMIT)).status_code == 201
    r = await transfer(client, a.token, b.email, 1)
    assert r.status_code == 422
    assert r.json()["code"] == "daily_limit_exceeded"
    assert await balance(client, a.token) == 3_000_000 - LIMIT


async def test_limit_resets_at_sao_paulo_midnight(client: AsyncClient, clock: FakeClock) -> None:
    a, b = await _funded(client), await user(client)
    clock.set(datetime(2026, 12, 22, 2, 59, 59, tzinfo=UTC))  # 23:59:59 on Dec 21 in São Paulo
    assert (await transfer(client, a.token, b.email, LIMIT)).status_code == 201
    assert (await transfer(client, a.token, b.email, 1)).status_code == 422
    clock.set(datetime(2026, 12, 22, 3, 0, 0, tzinfo=UTC))  # 00:00:00 on Dec 22
    assert (await transfer(client, a.token, b.email, 1)).status_code == 201


async def test_limit_is_per_sender(client: AsyncClient) -> None:
    a, b, c = await _funded(client), await _funded(client), await user(client)
    assert (await transfer(client, a.token, c.email, LIMIT)).status_code == 201
    assert (await transfer(client, b.token, c.email, LIMIT)).status_code == 201


async def test_refused_transfers_do_not_count(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 100)
    r = await transfer(client, a.token, b.email, 400_000)
    assert r.json()["code"] == "insufficient_funds"
    await deposit(client, a.token, 1_000_000)
    assert (await transfer(client, a.token, b.email, LIMIT)).status_code == 201


async def test_a_limit_refusal_leaves_room_for_a_smaller_transfer(client: AsyncClient) -> None:
    a, b = await _funded(client), await user(client)
    assert (await transfer(client, a.token, b.email, 400_000)).status_code == 201
    r = await transfer(client, a.token, b.email, 200_000)
    assert r.json()["code"] == "daily_limit_exceeded"
    assert (await transfer(client, a.token, b.email, 100_000)).status_code == 201
