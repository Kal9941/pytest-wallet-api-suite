"""Quotes and conversions: the price shown is the price paid, and it is paid once."""

import asyncio
from collections import Counter
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import (
    balances,
    bearer,
    convert,
    deposit,
    quote,
    transfer,
    user,
)
from tests.fakes import FakeAntifraud, FakeClock
from wallet.core.money import CONVERT_MAX_CENTS

pytestmark = pytest.mark.api

LEDGER = text(
    "SELECT w.user_id IS NULL AS house, w.currency, e.type, e.amount_cents FROM ledger_entries e"
    " JOIN wallets w ON w.id = e.wallet_id WHERE e.conversion_id IS NOT NULL"
    " ORDER BY 1, w.currency"
)


def refusal(r: Response) -> tuple[int, str]:
    return r.status_code, r.json()["code"]


async def quoted(client: AsyncClient, token: str, amount: int = 10_000, **kwargs: Any) -> str:
    r = await quote(client, token, amount, **kwargs)
    assert r.status_code == 201, r.text
    quote_id: str = r.json()["id"]
    return quote_id


async def set_rate(engine: AsyncEngine, currency: str, brl_micros: int, valid_from: Any) -> None:
    async with engine.begin() as c:
        await c.execute(
            text("INSERT INTO fx_rates (currency, brl_micros, valid_from) VALUES (:c, :r, :f)"),
            {"c": currency, "r": brl_micros, "f": valid_from},
        )


async def test_a_quote_shows_both_amounts_and_the_price(
    client: AsyncClient, clock: FakeClock
) -> None:
    me = await user(client)
    r = await quote(client, me.token, 10_000)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body.pop("id")
    expires = (clock.now() + timedelta(seconds=60)).isoformat().replace("+00:00", "Z")
    assert body == {
        "from_currency": "BRL",
        "to_currency": "USD",
        "from_cents": 10_000,
        "to_cents": 1_840,
        "rate": "5.4321",
        "expires_at": expires,
    }


async def test_a_conversion_moves_both_currencies_and_writes_four_entries(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    me = await user(client)
    await deposit(client, me.token, 25_000)
    r = await convert(client, me.token, await quoted(client, me.token))
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["from_cents"], body["to_cents"]) == (10_000, 1_840)
    assert body["balances"] == [
        {"currency": "BRL", "balance_cents": 15_000},
        {"currency": "USD", "balance_cents": 1_840},
    ]
    assert await balances(client, me.token) == {"BRL": 15_000, "USD": 1_840, "EUR": 0}
    async with owner_engine.connect() as c:
        assert [tuple(row) for row in await c.execute(LEDGER)] == [
            (False, "BRL", "convert_out", -10_000),
            (False, "USD", "convert_in", 1_840),
            (True, "BRL", "convert_in", 10_000),
            (True, "USD", "convert_out", -1_840),
        ]


async def test_the_statement_shows_both_sides_of_a_conversion(client: AsyncClient) -> None:
    me = await user(client)
    await deposit(client, me.token, 10_000)
    await convert(client, me.token, await quoted(client, me.token))
    sides = {
        "from_currency": "BRL",
        "from_cents": 10_000,
        "to_currency": "USD",
        "to_cents": 1_840,
        "rate": "5.4321",
    }
    for currency, kind, amount in (("BRL", "convert_out", -10_000), ("USD", "convert_in", 1_840)):
        r = await client.get(
            "/v1/wallet/statement", params={"currency": currency}, headers=bearer(me.token)
        )
        entry = r.json()["items"][0]
        assert (entry["type"], entry["amount_cents"], entry["conversion"]) == (kind, amount, sides)


async def test_the_quoted_price_survives_a_rate_change(
    client: AsyncClient, owner_engine: AsyncEngine, clock: FakeClock
) -> None:
    me = await user(client)
    await deposit(client, me.token, 20_000)
    held = await quoted(client, me.token)
    clock.advance(seconds=1)
    await set_rate(owner_engine, "USD", 10_000_000, clock.now())
    assert (await convert(client, me.token, held)).json()["to_cents"] == 1_840
    assert (await quote(client, me.token, 10_000)).json()["to_cents"] == 1_000


@pytest.mark.parametrize(("age", "expected"), [(59, (201, None)), (60, (422, "quote_expired"))])
async def test_a_quote_lives_for_60_seconds(
    client: AsyncClient, clock: FakeClock, age: int, expected: tuple[int, str | None]
) -> None:
    me = await user(client)
    await deposit(client, me.token, 10_000)
    held = await quoted(client, me.token)
    clock.advance(seconds=age)
    r = await convert(client, me.token, held)
    assert (r.status_code, r.json().get("code")) == expected
    assert (await balances(client, me.token))["USD"] == (1_840 if age < 60 else 0)


async def test_a_quote_is_used_once_and_says_so_even_after_it_expires(
    client: AsyncClient, clock: FakeClock
) -> None:
    me = await user(client)
    await deposit(client, me.token, 100_000)
    held = await quoted(client, me.token)
    first = await convert(client, me.token, held, key="convert-key-1")
    replay = await convert(client, me.token, held, key="convert-key-1")
    assert (replay.status_code, replay.json()) == (201, first.json())
    assert replay.headers["Idempotent-Replayed"] == "true"
    assert refusal(await convert(client, me.token, held)) == (422, "quote_used")
    clock.advance(seconds=61)
    assert refusal(await convert(client, me.token, held)) == (422, "quote_used")
    assert await balances(client, me.token) == {"BRL": 90_000, "USD": 1_840, "EUR": 0}


async def test_someone_elses_quote_looks_like_a_missing_one(client: AsyncClient) -> None:
    ana, eve = await user(client), await user(client)
    await deposit(client, eve.token, 10_000)
    theirs = await convert(client, eve.token, await quoted(client, ana.token))
    missing = await convert(client, eve.token, str(uuid4()))
    assert refusal(theirs) == (404, "quote_not_found")
    assert (theirs.status_code, theirs.content) == (missing.status_code, missing.content)


async def test_without_money_the_quote_can_still_be_used(client: AsyncClient) -> None:
    me = await user(client)
    await deposit(client, me.token, 9_999)
    held = await quoted(client, me.token)
    r = await convert(client, me.token, held)
    assert refusal(r) == (422, "insufficient_funds")
    assert "transfer" not in r.json()["detail"]
    assert (await balances(client, me.token))["BRL"] == 9_999
    await deposit(client, me.token, 100)
    assert (await convert(client, me.token, held)).status_code == 201


async def test_quotes_that_make_no_sense_are_refused(client: AsyncClient) -> None:
    me = await user(client)
    r = await quote(client, me.token, 100, pair=("USD", "USD"))
    assert refusal(r) == (422, "same_currency")
    assert refusal(await quote(client, me.token, 5)) == (422, "amount_too_small")
    assert (await quote(client, me.token, 6)).json()["to_cents"] == 1


@pytest.mark.parametrize("amount", [0, -1, CONVERT_MAX_CENTS + 1, 1.5, "100", None, True])
async def test_quote_amount_bounds(client: AsyncClient, amount: Any) -> None:
    me = await user(client)
    r = await quote(client, me.token, amount, pair=("USD", "BRL"))
    assert refusal(r) == (422, "validation_error")


async def test_quote_accepts_its_bounds(client: AsyncClient) -> None:
    me = await user(client)
    for amount, expected in ((1, 5), (CONVERT_MAX_CENTS, 543_210_000)):
        r = await quote(client, me.token, amount, pair=("USD", "BRL"))
        assert r.json()["to_cents"] == expected


async def test_a_conversion_is_not_a_transfer(
    client: AsyncClient, antifraud: FakeAntifraud
) -> None:
    ana, bia = await user(client), await user(client)
    await deposit(client, ana.token, 1_000_000)
    await deposit(client, ana.token, 500_000)
    big = await quoted(client, ana.token, 1_000_000)
    assert (await convert(client, ana.token, big)).status_code == 201
    assert antifraud.calls == []
    # The whole limit of the day is still there.
    assert (await transfer(client, ana.token, bia.email, 500_000)).status_code == 201


async def test_31st_quote_in_a_minute_is_throttled(client: AsyncClient, clock: FakeClock) -> None:
    ana, bia = await user(client), await user(client)
    assert [(await quote(client, ana.token, 100)).status_code for _ in range(30)] == [201] * 30
    clock.advance(seconds=1)
    r = await quote(client, ana.token, 100)
    assert (refusal(r), r.headers["Retry-After"]) == ((429, "rate_limited"), "59")
    assert (await quote(client, bia.token, 100)).status_code == 201
    clock.advance(seconds=59)
    assert (await quote(client, ana.token, 100)).status_code == 201


async def test_quotes_and_conversions_require_a_person(client: AsyncClient) -> None:
    assert refusal(await quote(client, "nonsense", 100)) == (401, "unauthorized")
    assert refusal(await convert(client, "nonsense", str(uuid4()))) == (401, "unauthorized")


@pytest.mark.concurrency
@pytest.mark.parametrize("money", [10_000, 1_000_000])
async def test_parallel_conversions_of_one_quote_convert_once(
    client: AsyncClient, money: int
) -> None:
    """Also with money for one only: the others must hear "used", not "no funds"."""
    me = await user(client)
    await deposit(client, me.token, money)
    held = await quoted(client, me.token)
    responses = await asyncio.gather(*(convert(client, me.token, held) for _ in range(20)))
    outcomes = Counter(r.json().get("code", "converted") for r in responses)
    assert outcomes == Counter({"converted": 1, "quote_used": 19})
    assert await balances(client, me.token) == {"BRL": money - 10_000, "USD": 1_840, "EUR": 0}


@pytest.mark.concurrency
async def test_parallel_conversions_never_overdraw(client: AsyncClient) -> None:
    me = await user(client)
    await deposit(client, me.token, 30_000)
    quotes = [await quoted(client, me.token) for _ in range(10)]
    responses = await asyncio.gather(*(convert(client, me.token, q) for q in quotes))
    outcomes = Counter(r.json().get("code", "converted") for r in responses)
    assert outcomes == Counter({"converted": 3, "insufficient_funds": 7})
    assert await balances(client, me.token) == {"BRL": 0, "USD": 5_520, "EUR": 0}
