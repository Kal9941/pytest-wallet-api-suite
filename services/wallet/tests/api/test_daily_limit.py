from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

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


async def test_every_currency_counts_in_reais_rounded_up(client: AsyncClient) -> None:
    a, b = await _funded(client), await user(client)
    await deposit(client, a.token, 10_000, currency="USD")
    assert (await transfer(client, a.token, b.email, 490_000)).status_code == 201
    # US$ 18,41 is R$ 100,0049…: it counts as R$ 100,01, one cent too much.
    r = await transfer(client, a.token, b.email, 1_841, currency="USD")
    assert (r.status_code, r.json()["code"]) == (422, "daily_limit_exceeded")
    assert (await transfer(client, a.token, b.email, 1_840, currency="USD")).status_code == 201


async def test_a_new_rate_does_not_rewrite_what_was_already_sent(
    client: AsyncClient, clock: FakeClock, owner_engine: AsyncEngine
) -> None:
    a, b = await _funded(client), await user(client)
    await deposit(client, a.token, 1_000_000, currency="USD")
    new_rate = text(
        "INSERT INTO fx_rates (currency, brl_micros, valid_from) VALUES ('USD', :r, :f)"
    )
    async with owner_engine.begin() as c:
        await c.execute(new_rate, {"r": 10_000_000, "f": clock.now() + timedelta(hours=1)})
    # Before the new rate is valid: US$ 900,00 at 5.4321 is R$ 4.888,89.
    assert (await transfer(client, a.token, b.email, 90_000, currency="USD")).status_code == 201
    clock.advance(hours=1)
    # From that instant on a dollar costs R$ 10,00, and R$ 111,11 are left.
    r = await transfer(client, a.token, b.email, 1_112, currency="USD")
    assert r.json()["code"] == "daily_limit_exceeded"
    assert (await transfer(client, a.token, b.email, 1_111, currency="USD")).status_code == 201
    assert (await transfer(client, a.token, b.email, 1)).status_code == 201
    assert (await transfer(client, a.token, b.email, 1)).json()["code"] == "daily_limit_exceeded"
