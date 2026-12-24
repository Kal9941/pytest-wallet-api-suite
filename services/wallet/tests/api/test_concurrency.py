"""Real parallel requests against the real database: invariants, never who won."""

import asyncio
from collections import Counter

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import balance, balances, bearer, convert, deposit, idem, quote, transfer, user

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


async def test_parallel_transfers_in_three_currencies_share_the_daily_limit(
    client: AsyncClient,
) -> None:
    a, b = await user(client), await user(client)
    # Each is R$ 1.000,00 or a cent less, so exactly five fit in the day.
    amounts = {"BRL": 100_000, "USD": 18_409, "EUR": 15_820}
    for currency in amounts:
        await deposit(client, a.token, 1_000_000, currency=currency)
    responses = await asyncio.gather(
        *(
            transfer(client, a.token, b.email, amount, currency=currency)
            for _ in range(4)
            for currency, amount in amounts.items()
        )
    )
    assert _outcomes(list(responses)) == Counter({"201": 5, "daily_limit_exceeded": 7})


async def test_crossed_transfers_in_mixed_currencies_never_deadlock(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    currencies = ("BRL", "USD", "EUR")
    for person in (a, b):
        for currency in currencies:
            await deposit(client, person.token, 10_000, currency=currency)
    responses = await asyncio.gather(
        *(
            transfer(client, sender.token, receiver.email, 10, currency=currencies[i % 3])
            for i in range(25)
            for sender, receiver in ((a, b), (b, a))
        )
    )
    assert _outcomes(list(responses)) == Counter({"201": 50})
    of_a, of_b = await balances(client, a.token), await balances(client, b.token)
    assert {c: of_a[c] + of_b[c] for c in currencies} == dict.fromkeys(currencies, 20_000)


async def test_conversions_crossed_with_transfers_never_deadlock(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    a, b = await user(client), await user(client)
    pairs = (("BRL", "USD"), ("USD", "BRL"), ("USD", "EUR"), ("EUR", "BRL"))
    for person in (a, b):
        for currency in ("BRL", "USD", "EUR"):
            await deposit(client, person.token, 100_000, currency=currency)
    quotes = [
        (person, (await quote(client, person.token, 1_000, pair=pair)).json()["id"])
        for person in (a, b)
        for pair in pairs * 3
    ]
    responses = await asyncio.gather(
        *(convert(client, person.token, quote_id) for person, quote_id in quotes),
        *(
            transfer(client, sender.token, receiver.email, 10, currency=currency)
            for currency in ("BRL", "USD", "EUR", "BRL")
            for sender, receiver in ((a, b), (b, a)) * 2
        ),
    )
    assert _outcomes(list(responses)) == Counter({"201": 40})
    async with owner_engine.connect() as c:
        rows = await c.execute(
            text(
                "SELECT w.currency, SUM(e.amount_cents) FROM ledger_entries e"
                " JOIN wallets w ON w.id = e.wallet_id GROUP BY w.currency"
            )
        )
        assert {row[0]: row[1] for row in rows} == dict.fromkeys(("BRL", "USD", "EUR"), 200_000)
        wrong = await c.execute(
            text(
                "SELECT w.id FROM wallets w LEFT JOIN ledger_entries e ON e.wallet_id = w.id"
                " WHERE w.user_id IS NOT NULL GROUP BY w.id"
                " HAVING w.balance_cents <> COALESCE(SUM(e.amount_cents), 0)"
            )
        )
        assert wrong.all() == []
