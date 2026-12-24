"""Every transfer is assessed; a denial is final, an outage is not, and neither moves money."""

import asyncio
import logging
from datetime import datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.contract.answers import APPROVED, DENIED_NEW_ACCOUNT
from tests.factories import balance, deposit, transfer, user
from tests.fakes import FakeAntifraud, FakeClock
from wallet.api.errors import AntifraudUnavailable
from wallet.clients.antifraud import Assessment, TransferFacts
from wallet.core.money import BIGINT_MAX
from wallet.services import idempotency

pytestmark = pytest.mark.api

REPLAYED = "Idempotent-Replayed"
KEY = "antifraud-key-1"


async def transfer_rows(owner_engine: AsyncEngine) -> int:
    async with owner_engine.connect() as c:
        return int((await c.execute(text("SELECT count(*) FROM transfers"))).scalar_one())


async def born(owner_engine: AsyncEngine, email: str, created_at: datetime) -> None:
    async with owner_engine.begin() as c:
        await c.execute(
            text("UPDATE users SET created_at = :at WHERE email = :email"),
            {"at": created_at, "email": email},
        )


def assert_unavailable(r: Response) -> None:
    assert (r.status_code, r.json()["code"]) == (503, "antifraud_unavailable")
    assert r.headers["content-type"] == "application/problem+json"
    assert r.headers["Retry-After"] == "5"
    assert REPLAYED not in r.headers


async def test_denied_transfer_moves_nothing(
    client: AsyncClient, antifraud: FakeAntifraud, owner_engine: AsyncEngine
) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    antifraud.answer = DENIED_NEW_ACCOUNT
    r = await transfer(client, a.token, b.email, 400)
    assert (r.status_code, r.json()["code"]) == (422, "transfer_denied")
    assert "new_account" not in r.text
    assert await balance(client, a.token) == 1_000
    assert await balance(client, b.token) == 0
    assert await transfer_rows(owner_engine) == 0


async def test_denial_reason_reaches_the_operator_log(
    client: AsyncClient, antifraud: FakeAntifraud, caplog: pytest.LogCaptureFixture
) -> None:
    """The client never sees the rule, so the log is the only place to find it. The shipped
    image has no logging setup: Python prints only WARNING and above."""
    a, b = await user(client), await user(client)
    antifraud.answer = DENIED_NEW_ACCOUNT
    await transfer(client, a.token, b.email, 400)
    (record,) = [r for r in caplog.records if "transfer denied" in r.getMessage()]
    assert record.levelno >= logging.WARNING
    assert "new_account_high_amount" in record.getMessage()
    assert a.email not in record.getMessage()


async def test_denial_is_replayed(client: AsyncClient, antifraud: FakeAntifraud) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    antifraud.answer = DENIED_NEW_ACCOUNT
    first = await transfer(client, a.token, b.email, 400, key=KEY)
    antifraud.answer = APPROVED
    again = await transfer(client, a.token, b.email, 400, key=KEY)
    assert (again.status_code, again.content) == (422, first.content)
    assert again.headers[REPLAYED] == "true"
    assert len(antifraud.calls) == 1


async def test_outage_moves_nothing(
    client: AsyncClient, antifraud: FakeAntifraud, owner_engine: AsyncEngine
) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    antifraud.answer = AntifraudUnavailable()
    assert_unavailable(await transfer(client, a.token, b.email, 400))
    assert await balance(client, a.token) == 1_000
    assert await balance(client, b.token) == 0
    assert await transfer_rows(owner_engine) == 0


async def test_same_key_completes_once_after_an_outage(
    client: AsyncClient, antifraud: FakeAntifraud
) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    antifraud.answer = AntifraudUnavailable()
    assert_unavailable(await transfer(client, a.token, b.email, 400, key=KEY))
    antifraud.answer = APPROVED
    done = await transfer(client, a.token, b.email, 400, key=KEY)
    assert done.status_code == 201
    assert REPLAYED not in done.headers
    again = await transfer(client, a.token, b.email, 400, key=KEY)
    assert (again.status_code, again.content) == (201, done.content)
    assert again.headers[REPLAYED] == "true"
    assert await balance(client, a.token) == 600
    assert await balance(client, b.token) == 400


async def test_outage_is_answered_even_if_the_key_cannot_be_released(
    client: AsyncClient,
    antifraud: FakeAntifraud,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken(_: AsyncSession, __: idempotency.Reservation) -> bool:
        raise RuntimeError("database gone")

    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    antifraud.answer = AntifraudUnavailable()
    with monkeypatch.context() as m:
        m.setattr(idempotency, "release", broken)
        assert_unavailable(await transfer(client, a.token, b.email, 400, key=KEY))
    antifraud.answer = APPROVED
    clock.advance(seconds=30)  # the lease of the stuck key ends
    assert (await transfer(client, a.token, b.email, 400, key=KEY)).status_code == 201


async def test_replay_does_not_ask_again(client: AsyncClient, antifraud: FakeAntifraud) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    for _ in range(2):
        r = await transfer(client, a.token, b.email, 400, key=KEY)
        assert r.status_code == 201
    assert len(antifraud.calls) == 1


async def test_unknown_key_and_self_transfer_are_not_assessed(
    client: AsyncClient, antifraud: FakeAntifraud
) -> None:
    a = await user(client)
    codes = [
        (await transfer(client, a.token, key, 100)).json()["code"]
        for key in ("nobody@example.com", a.email)
    ]
    assert codes == ["key_not_found", "self_transfer"]
    assert antifraud.calls == []


async def test_facts_sent(
    client: AsyncClient, antifraud: FakeAntifraud, clock: FakeClock, owner_engine: AsyncEngine
) -> None:
    a, b, c = await user(client), await user(client), await user(client)
    await born(owner_engine, a.email, clock.now() - timedelta(seconds=90))
    await deposit(client, a.token, 10_000)
    for receiver in (b, b, c):
        assert (await transfer(client, a.token, receiver.email, 500)).status_code == 201
    # B never sent anything to A: receiving from someone is not having paid them.
    assert (await transfer(client, b.token, a.email, 100)).status_code == 201
    assert antifraud.calls[:3] == [
        TransferFacts(500, 90, True),
        TransferFacts(500, 90, False),
        TransferFacts(500, 90, True),
    ]
    assert antifraud.calls[3].first_transfer_to_recipient is True


async def test_account_from_the_future_has_age_zero(
    client: AsyncClient, antifraud: FakeAntifraud, clock: FakeClock, owner_engine: AsyncEngine
) -> None:
    a, b = await user(client), await user(client)
    await born(owner_engine, a.email, clock.now() + timedelta(hours=1))
    await deposit(client, a.token, 1_000)
    await transfer(client, a.token, b.email, 400)
    assert antifraud.calls[0].account_age_seconds == 0


async def test_no_lock_or_transaction_while_waiting(
    client: AsyncClient,
    app: FastAPI,
    antifraud: FakeAntifraud,
    owner_engine: AsyncEngine,
) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    await deposit(client, b.token, 1_000)
    asked, answer = asyncio.Event(), asyncio.Event()

    class HoldsTheFirst(FakeAntifraud):
        async def assess(self, facts: TransferFacts) -> Assessment:
            if not self.calls:
                self.calls.append(facts)
                asked.set()
                await answer.wait()
            return await super().assess(facts)

    app.state.antifraud = HoldsTheFirst()  # the ``antifraud`` fixture restores the default
    held = asyncio.create_task(transfer(client, a.token, b.email, 400))
    try:
        await asyncio.wait_for(asked.wait(), 5)
        async with owner_engine.connect() as c:
            idle = await c.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity"
                    " WHERE usename = 'wallet_app' AND state LIKE 'idle in transaction%'"
                )
            )
            assert idle.scalar_one() == 0
        crossed = await asyncio.wait_for(transfer(client, b.token, a.email, 100), 5)
        assert crossed.status_code == 201
        assert not held.done()
    finally:
        answer.set()
    assert (await held).status_code == 201
    assert await balance(client, a.token) == 700
    assert await balance(client, b.token) == 1_300


async def test_risk_is_judged_in_reais_and_over_every_currency(
    client: AsyncClient, antifraud: FakeAntifraud
) -> None:
    ana, bia = await user(client), await user(client)
    for currency in ("BRL", "USD", "EUR"):
        await deposit(client, ana.token, 10_000, currency=currency)
    for amount, currency in ((1_841, "USD"), (100, "BRL"), (1, "EUR")):
        r = await transfer(client, ana.token, bia.email, amount, currency=currency)
        assert r.status_code == 201, r.text
    assert [c.amount_cents for c in antifraud.calls] == [10_001, 100, 7]
    # Known since the first one, whatever the currency was.
    assert [c.first_transfer_to_recipient for c in antifraud.calls] == [True, False, False]


async def test_the_largest_amount_in_dollars_is_a_refusal_not_a_crash(
    client: AsyncClient, antifraud: FakeAntifraud
) -> None:
    ana, bia = await user(client), await user(client)
    r = await transfer(client, ana.token, bia.email, BIGINT_MAX, currency="USD")
    assert (r.status_code, r.json()["code"]) == (422, "insufficient_funds")
    assert antifraud.calls[0].amount_cents > BIGINT_MAX  # in reais: the contract has no maximum
