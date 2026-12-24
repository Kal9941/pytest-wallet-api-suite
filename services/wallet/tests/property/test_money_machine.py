"""Hypothesis state machine: random deposits, transfers, quotes, conversions, rate changes,
retries and clock jumps against the real API and database. After every step, no money was
created, lost or duplicated in any currency.

The test is a plain ``def``: the machine owns an ``asyncio.Runner`` and builds its own app,
client and engines inside it, so Hypothesis can drive the async app step by step.
"""

import asyncio
import math
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from typing import Any, ClassVar
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient, Response
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    invariant,
    precondition,
    rule,
    run_state_machine_as_test,
)
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.conftest import clean
from tests.factories import PASSWORD, bearer
from tests.fakes import FakeAntifraud, FakeClock
from wallet.core.clock import business_date
from wallet.core.config import Settings
from wallet.core.money import CURRENCIES, Currency
from wallet.main import create_app

pytestmark = pytest.mark.property

START = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)
LIMIT = 500_000
USERS = 3
KEY_TTL = timedelta(hours=24)
QUOTE_TTL = timedelta(seconds=60)
RATES: dict[Currency, int] = {"BRL": 1_000_000, "USD": 5_432_100, "EUR": 6_321_000}

currencies = st.sampled_from(CURRENCIES)

PER_CURRENCY = text(
    "SELECT w.currency, COALESCE(SUM(w.balance_cents), 0) +"
    " (SELECT COALESCE(SUM(e.amount_cents), 0) FROM ledger_entries e"
    " JOIN wallets h ON h.id = e.wallet_id"
    " WHERE h.user_id IS NULL AND h.currency = w.currency)"
    " FROM wallets w GROUP BY w.currency"
)
# Each of the four sides once, with the amount that the quote promised.
BROKEN_CONVERSIONS = text(
    "SELECT count(*) FROM conversions c JOIN quotes q ON q.id = c.quote_id WHERE ARRAY("
    " SELECT concat_ws(' ', w.user_id, w.currency, e.type, e.amount_cents) AS side"
    " FROM ledger_entries e JOIN wallets w ON w.id = e.wallet_id"
    " WHERE e.conversion_id = c.id ORDER BY side"
    ") IS DISTINCT FROM ARRAY(SELECT side FROM (VALUES"
    " (concat_ws(' ', q.user_id, q.from_currency, 'convert_out', -q.from_cents)),"
    " (concat_ws(' ', q.from_currency, 'convert_in', q.from_cents)),"
    " (concat_ws(' ', q.to_currency, 'convert_out', -q.to_cents)),"
    " (concat_ws(' ', q.user_id, q.to_currency, 'convert_in', q.to_cents))) v (side) ORDER BY side)"
)


@dataclass(frozen=True)
class Sent:
    token: str
    path: str
    body: dict[str, Any]
    key: str
    status: int
    response: dict[str, Any]
    at: datetime


@dataclass
class Quoted:
    owner: dict[str, str]
    id: str
    pair: tuple[Currency, Currency]
    give: int
    get: int
    at: datetime
    used: bool = False


class MoneyMachine(RuleBasedStateMachine):
    settings: ClassVar[Settings]
    reached: ClassVar[Counter[str]] = Counter()

    def __init__(self) -> None:
        super().__init__()
        self.runner = asyncio.Runner()
        self.clock = FakeClock(START)
        roomy = self.settings.model_copy(update={"quote_rate_limit": 1_000_000})
        self.app = create_app(roomy, clock=self.clock, antifraud=FakeAntifraud())
        self.client = AsyncClient(transport=ASGITransport(app=self.app), base_url="http://test")
        self.owner = create_async_engine(self.settings.migrations_database_url)
        self.run(self._truncate())
        self.users = [self.run(self._signup(i)) for i in range(USERS)]
        self.balance = {(u["email"], c): 0 for u in self.users for c in CURRENCIES}
        self.deposited: Counter[Currency] = Counter()
        self.rates = dict(RATES)
        self.quotes: list[Quoted] = []
        self.day_total: dict[tuple[str, date], int] = {}
        self.history: list[Sent] = []
        for i in range(USERS):  # rich enough that large transfers reach the daily limit
            for currency in CURRENCIES:
                self.deposit(i, 1_000_000, currency)

    def run(self, coro: Any) -> Any:
        return self.runner.run(coro)

    async def _truncate(self) -> None:
        async with self.owner.begin() as c:
            await clean(c)

    async def _signup(self, i: int) -> dict[str, str]:
        email = f"m{i}-{uuid4().hex[:6]}@example.com"
        r = await self.client.post(
            "/v1/auth/signup", json={"name": f"M{i}", "email": email, "password": PASSWORD}
        )
        assert r.status_code == 201, r.text
        r = await self.client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
        return {"email": email, "token": r.json()["access_token"]}

    def _post(self, token: str, path: str, body: dict[str, Any], key: str) -> Response:
        headers = {**bearer(token), "Idempotency-Key": key}
        response: Response = self.run(self.client.post(path, json=body, headers=headers))
        return response

    def _send(self, token: str, path: str, body: dict[str, Any]) -> Response:
        key = uuid4().hex
        r = self._post(token, path, body, key)
        assert "Idempotent-Replayed" not in r.headers
        self.history.append(Sent(token, path, body, key, r.status_code, r.json(), self.clock.now()))
        return r

    @rule(who=st.integers(0, USERS - 1), amount=st.integers(100, 1_000_000), currency=currencies)
    def deposit(self, who: int, amount: int, currency: Currency) -> None:
        u = self.users[who]
        body = {"amount_cents": amount, "currency": currency}
        r = self._send(u["token"], "/v1/wallet/deposits", body)
        assert r.status_code == 201, r.text
        self.balance[u["email"], currency] += amount
        self.deposited[currency] += amount

    @rule(
        sender=st.integers(0, USERS - 1),
        receiver=st.integers(0, USERS - 1),
        # Biased toward the limit's edges so a day's total crosses 500_000 often.
        amount=st.one_of(st.integers(1, 600_000), st.sampled_from([250_000, 500_000])),
        currency=currencies,
    )
    def transfer(self, sender: int, receiver: int, amount: int, currency: Currency) -> None:
        s, t = self.users[sender], self.users[receiver]
        day = (s["email"], business_date(self.clock.now()))
        in_reais = math.ceil(Fraction(amount * self.rates[currency], 1_000_000))
        if sender == receiver:
            expected = "self_transfer"
        elif amount > self.balance[s["email"], currency]:
            expected = "insufficient_funds"
        elif self.day_total.get(day, 0) + in_reais > LIMIT:
            expected = "daily_limit_exceeded"
        else:
            expected = "created"
        body = {"to_key": t["email"], "amount_cents": amount, "currency": currency}
        r = self._send(s["token"], "/v1/transfers", body)
        self.reached[f"transfer {expected}"] += 1
        if expected == "created":
            assert r.status_code == 201, r.text
            self.balance[s["email"], currency] -= amount
            self.balance[t["email"], currency] += amount
            self.day_total[day] = self.day_total.get(day, 0) + in_reais
        else:
            assert r.status_code == 422, r.text
            assert r.json()["code"] == expected

    @rule(
        sender=st.integers(0, USERS - 1),
        pair=st.permutations(CURRENCIES).map(lambda order: (order[0], order[1])),
        reais=st.integers(200_000, 400_000),
    )
    def spend_the_day_in_two_currencies(
        self, sender: int, pair: tuple[Currency, Currency], reais: int
    ) -> None:
        """Each one fits in the limit; together they often do not."""
        for currency in pair:
            amount = reais * 1_000_000 // self.rates[currency]
            self.transfer(sender, (sender + 1) % USERS, amount, currency)

    @rule(
        who=st.integers(0, USERS - 1),
        pair=st.tuples(currencies, currencies),
        amount=st.one_of(st.integers(1, 300_000), st.integers(1, 10)),
    )
    def quote(self, who: int, pair: tuple[Currency, Currency], amount: int) -> None:
        u = self.users[who]
        exact = Fraction(amount * self.rates[pair[0]], self.rates[pair[1]])
        get = math.floor(exact)
        body = {"from_currency": pair[0], "to_currency": pair[1], "amount_cents": amount}
        r = self.run(self.client.post("/v1/quotes", json=body, headers=bearer(u["token"])))
        if pair[0] == pair[1] or get == 0:
            assert r.status_code == 422, r.text
            refusal = "same_currency" if pair[0] == pair[1] else "amount_too_small"
            assert r.json()["code"] == refusal
            return
        assert r.status_code == 201, r.text
        assert r.json()["to_cents"] == get
        self.quotes.append(Quoted(u, r.json()["id"], pair, amount, get, self.clock.now()))

    @rule(
        who=st.integers(0, USERS - 1),
        pair=st.permutations(CURRENCIES).map(lambda order: (order[0], order[1])),
        amount=st.integers(100, 1_500_000),
        seconds=st.sampled_from([0, 59, 60]),
    )
    def quote_and_convert(
        self, who: int, pair: tuple[Currency, Currency], amount: int, seconds: int
    ) -> None:
        self.quote(who, pair, amount)
        self.clock.advance(seconds=seconds)
        self._convert(self.quotes[-1])

    @precondition(lambda self: bool(self.quotes))
    @rule(data=st.data())
    def convert_an_earlier_quote(self, data: st.DataObject) -> None:
        self._convert(data.draw(st.sampled_from(self.quotes)))

    def _convert(self, q: Quoted) -> None:
        email = q.owner["email"]
        if q.used:
            expected = "quote_used"
        elif self.clock.now() - q.at >= QUOTE_TTL:
            expected = "quote_expired"
        elif q.give > self.balance[email, q.pair[0]]:
            expected = "insufficient_funds"
        else:
            expected = "created"
        r = self._send(q.owner["token"], "/v1/conversions", {"quote_id": q.id})
        self.reached[f"conversion {expected}"] += 1
        if expected == "created":
            assert r.status_code == 201, r.text
            assert (r.json()["from_cents"], r.json()["to_cents"]) == (q.give, q.get)
            self.balance[email, q.pair[0]] -= q.give
            self.balance[email, q.pair[1]] += q.get
            q.used = True
        else:
            assert r.status_code == 422, r.text
            assert r.json()["code"] == expected

    @rule(currency=st.sampled_from(["USD", "EUR"]), brl_micros=st.integers(500_000, 20_000_000))
    def change_rate(self, currency: Currency, brl_micros: int) -> None:
        async def insert() -> None:
            async with self.owner.begin() as c:
                await c.execute(
                    text(
                        "INSERT INTO fx_rates (currency, brl_micros, valid_from)"
                        " VALUES (:c, :r, :f)"
                    ),
                    {"c": currency, "r": brl_micros, "f": self.clock.now()},
                )

        self.clock.advance(seconds=1)  # one rate per currency and instant
        self.run(insert())
        self.rates[currency] = brl_micros

    def _recent(self) -> list[Sent]:
        return [h for h in self.history if self.clock.now() - h.at < KEY_TTL]

    @precondition(lambda self: bool(self._recent()))
    @rule(data=st.data())
    def retry(self, data: st.DataObject) -> None:
        sent = data.draw(st.sampled_from(self._recent()))
        r = self._post(sent.token, sent.path, sent.body, sent.key)
        assert r.status_code == sent.status
        assert r.json() == sent.response
        assert r.headers["Idempotent-Replayed"] == "true"
        media = "application/problem+json" if sent.status >= 400 else "application/json"
        assert r.headers["content-type"].startswith(media)

    @precondition(lambda self: bool(self._recent()))
    @rule(data=st.data())
    def reuse_key_with_other_body(self, data: st.DataObject) -> None:
        sent = data.draw(st.sampled_from(self._recent()))
        if sent.path == "/v1/conversions":
            other = {"quote_id": str(uuid4())}
        else:
            amount = sent.body["amount_cents"]
            # A different but still valid amount (deposits cap at 1_000_000, floor at 100).
            other = {**sent.body, "amount_cents": amount - 1 if amount > 100 else amount + 1}
        r = self._post(sent.token, sent.path, other, sent.key)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "idempotency_key_reused"

    @rule(hours=st.integers(1, 30))
    def advance_clock(self, hours: int) -> None:
        self.clock.advance(hours=hours)

    @rule(seconds=st.sampled_from([1, 59, 60]))
    def wait(self, seconds: int) -> None:
        self.clock.advance(seconds=seconds)

    @invariant()
    def api_balances_match_the_model(self) -> None:
        for u in self.users:
            r = self.run(self.client.get("/v1/wallet", headers=bearer(u["token"])))
            assert r.json()["balance_cents"] == self.balance[u["email"], "BRL"]
            found = {b["currency"]: b["balance_cents"] for b in r.json()["balances"]}
            assert found == {c: self.balance[u["email"], c] for c in CURRENCIES}

    @invariant()
    def database_conserves_money(self) -> None:
        async def check() -> None:
            async with self.owner.connect() as c:
                # People and the house together hold exactly what was deposited, per currency.
                held = {row[0]: row[1] for row in await c.execute(PER_CURRENCY)}
                assert held == {currency: self.deposited[currency] for currency in CURRENCIES}
                assert (await c.execute(BROKEN_CONVERSIONS)).scalar_one() == 0
                mismatched = (
                    await c.execute(
                        text(
                            "SELECT count(*) FROM wallets w WHERE w.balance_cents < 0"
                            " OR w.balance_cents <> (SELECT COALESCE(SUM(amount_cents), 0)"
                            " FROM ledger_entries l WHERE l.wallet_id = w.id)"
                        )
                    )
                ).scalar_one()
                assert mismatched == 0
                over = (
                    await c.execute(
                        text(
                            "SELECT count(*) FROM (SELECT 1 FROM transfers t"
                            " JOIN wallets w ON w.id = t.from_wallet_id"
                            " GROUP BY w.user_id, t.business_date"
                            " HAVING SUM(t.brl_cents) > :limit) days"
                        ),
                        {"limit": LIMIT},
                    )
                ).scalar_one()
                assert over == 0

        self.run(check())

    def teardown(self) -> None:
        async def close() -> None:
            await self.client.aclose()
            await self.app.state.engine.dispose()
            await self._truncate()
            await self.owner.dispose()

        self.run(close())
        self.runner.close()


def test_money_machine(settings: Settings) -> None:
    MoneyMachine.settings = settings
    run_state_machine_as_test(MoneyMachine)
    # A run that never got there proves nothing about it.
    for outcome in ("created", "insufficient_funds", "quote_used", "quote_expired"):
        assert MoneyMachine.reached[f"conversion {outcome}"] > 0, MoneyMachine.reached
    for outcome in ("created", "daily_limit_exceeded"):
        assert MoneyMachine.reached[f"transfer {outcome}"] > 0, MoneyMachine.reached
