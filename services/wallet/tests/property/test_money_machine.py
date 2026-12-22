"""Hypothesis state machine: random deposits, transfers, retries and clock jumps against
the real API and database. After every step, no money was created, lost or duplicated.

The test is a plain ``def``: the machine owns an ``asyncio.Runner`` and builds its own app,
client and engines inside it, so Hypothesis can drive the async app step by step.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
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

from tests.conftest import TABLES
from tests.factories import PASSWORD, bearer
from tests.fakes import FakeAntifraud, FakeClock
from wallet.core.clock import business_date
from wallet.core.config import Settings
from wallet.main import create_app

pytestmark = pytest.mark.property

START = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)
LIMIT = 500_000
USERS = 3
KEY_TTL = timedelta(hours=24)


@dataclass(frozen=True)
class Sent:
    token: str
    path: str
    body: dict[str, Any]
    key: str
    status: int
    response: dict[str, Any]
    at: datetime


class MoneyMachine(RuleBasedStateMachine):
    settings: ClassVar[Settings]

    def __init__(self) -> None:
        super().__init__()
        self.runner = asyncio.Runner()
        self.clock = FakeClock(START)
        self.app = create_app(self.settings, clock=self.clock, antifraud=FakeAntifraud())
        self.client = AsyncClient(transport=ASGITransport(app=self.app), base_url="http://test")
        self.owner = create_async_engine(self.settings.migrations_database_url)
        self.run(self._truncate())
        self.users = [self.run(self._signup(i)) for i in range(USERS)]
        self.balance = {u["email"]: 0 for u in self.users}
        self.deposited = 0
        self.day_total: dict[tuple[str, date], int] = {}
        self.history: list[Sent] = []
        for i in range(USERS):  # rich enough that large transfers reach the daily limit
            self.deposit(i, 1_000_000)

    def run(self, coro: Any) -> Any:
        return self.runner.run(coro)

    async def _truncate(self) -> None:
        async with self.owner.begin() as c:
            await c.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))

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

    @rule(who=st.integers(0, USERS - 1), amount=st.integers(100, 1_000_000))
    def deposit(self, who: int, amount: int) -> None:
        u = self.users[who]
        r = self._send(u["token"], "/v1/wallet/deposits", {"amount_cents": amount})
        assert r.status_code == 201, r.text
        self.balance[u["email"]] += amount
        self.deposited += amount

    @rule(
        sender=st.integers(0, USERS - 1),
        receiver=st.integers(0, USERS - 1),
        # Biased toward the limit's edges so a day's total crosses 500_000 often.
        amount=st.one_of(st.integers(1, 600_000), st.sampled_from([250_000, 500_000])),
    )
    def transfer(self, sender: int, receiver: int, amount: int) -> None:
        s, t = self.users[sender], self.users[receiver]
        day = (s["email"], business_date(self.clock.now()))
        if sender == receiver:
            expected = "self_transfer"
        elif amount > self.balance[s["email"]]:
            expected = "insufficient_funds"
        elif self.day_total.get(day, 0) + amount > LIMIT:
            expected = "daily_limit_exceeded"
        else:
            expected = "created"
        r = self._send(s["token"], "/v1/transfers", {"to_key": t["email"], "amount_cents": amount})
        if expected == "created":
            assert r.status_code == 201, r.text
            self.balance[s["email"]] -= amount
            self.balance[t["email"]] += amount
            self.day_total[day] = self.day_total.get(day, 0) + amount
        else:
            assert r.status_code == 422, r.text
            assert r.json()["code"] == expected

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
        amount = sent.body["amount_cents"]
        # A different but still valid amount (deposits cap at 1_000_000, floor at 100).
        other = {**sent.body, "amount_cents": amount - 1 if amount > 100 else amount + 1}
        r = self._post(sent.token, sent.path, other, sent.key)
        assert r.status_code == 422, r.text
        assert r.json()["code"] == "idempotency_key_reused"

    @rule(hours=st.integers(1, 30))
    def advance_clock(self, hours: int) -> None:
        self.clock.advance(hours=hours)

    @invariant()
    def api_balances_match_the_model(self) -> None:
        for u in self.users:
            r = self.run(self.client.get("/v1/wallet", headers=bearer(u["token"])))
            assert r.json()["balance_cents"] == self.balance[u["email"]]

    @invariant()
    def database_conserves_money(self) -> None:
        async def check() -> None:
            async with self.owner.connect() as c:
                total = (
                    await c.execute(text("SELECT COALESCE(SUM(balance_cents), 0) FROM wallets"))
                ).scalar_one()
                assert total == self.deposited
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
                            "SELECT count(*) FROM (SELECT 1 FROM transfers"
                            " GROUP BY from_wallet_id, business_date"
                            " HAVING SUM(amount_cents) > :limit) t"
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
