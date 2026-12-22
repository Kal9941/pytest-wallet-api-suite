"""Deposit from the home page: one key, one deposit, whatever is clicked or resent."""

import asyncio
from uuid import UUID

import pytest
from fastapi import FastAPI, Request
from httpx import AsyncClient, Response
from sqlalchemy import text

from tests.factories import balance, user
from tests.web.helpers import alert_titles, cookie_of, field, sign_in
from wallet.api.errors import AppError, InsufficientFunds
from wallet.api.idempotency import run_idempotent
from wallet.schemas.wallet import DepositIn
from wallet.services import auth
from wallet.services import wallet as wallet_service
from wallet.web import home
from wallet.web.outcomes import ANSWER, Outcome, settle

pytestmark = pytest.mark.web

HTMX = {"HX-Request": "true"}


async def key_of(web: AsyncClient) -> str:
    return field((await web.get("/")).text, "idempotency_key")["value"] or ""


async def post_deposit(web: AsyncClient, amount: str, key: str) -> Response:
    form = {"amount": amount, "idempotency_key": key}
    return await web.post("/deposits", data=form, headers=HTMX)


async def test_deposit_updates_the_home_fragments(web: AsyncClient, client: AsyncClient) -> None:
    ana = await user(client)
    await sign_in(web, ana.email)
    key = await key_of(web)
    r = await post_deposit(web, "1.234,56", key)
    assert r.status_code == 200
    assert "<html" not in r.text  # fragments, not a page
    assert r.text.count("hx-swap-oob") == 2
    assert "R$ 1.234,56" in r.text
    assert "+R$ 1.234,56" in r.text
    assert field(r.text, "idempotency_key")["value"] not in (key, "", None)
    assert await balance(client, ana.token) == 123_456


async def test_same_key_deposits_once(web: AsyncClient, client: AsyncClient) -> None:
    ana = await user(client)
    await sign_in(web, ana.email)
    key = await key_of(web)
    first, again = await post_deposit(web, "10", key), await post_deposit(web, "10", key)
    assert first.status_code == again.status_code == 200
    assert await balance(client, ana.token) == 1_000

    key = await key_of(web)
    answers = await asyncio.gather(*(post_deposit(web, "10", key) for _ in range(10)))
    assert {r.status_code for r in answers} <= {200, 409}
    assert any(r.status_code == 200 for r in answers)
    assert await balance(client, ana.token) == 2_000
    for r in answers:
        if r.status_code == 409:
            assert alert_titles(r.text) == ["Still processing"]
            assert field(r.text, "idempotency_key")["value"] == key


@pytest.mark.parametrize(
    ("typed", "status", "cents"),
    [("0,99", 422, 0), ("1,00", 200, 100), ("10.000,00", 200, 1_000_000), ("10.000,01", 422, 0)],
)
async def test_deposit_boundaries(
    web: AsyncClient, client: AsyncClient, typed: str, status: int, cents: int
) -> None:
    ana = await user(client)
    await sign_in(web, ana.email)
    r = await post_deposit(web, typed, await key_of(web))
    assert r.status_code == status
    assert await balance(client, ana.token) == cents
    if status == 422:
        shown = field(r.text, "amount")
        assert shown["error"] == "Enter an amount from R$ 1,00 to R$ 10.000,00."


async def test_deposit_format_error(web: AsyncClient, client: AsyncClient) -> None:
    await sign_in(web, (await user(client)).email)
    key = await key_of(web)
    r = await post_deposit(web, "10,5", key)
    assert r.status_code == 422
    shown = field(r.text, "amount")
    assert (shown["value"], shown["error"]) == ("10,5", "Use the format 1.234,56.")
    assert shown["aria-invalid"] == "true"
    assert field(r.text, "idempotency_key")["value"] == key


async def test_malformed_key_is_refused(web: AsyncClient, client: AsyncClient) -> None:
    ana = await user(client)
    await sign_in(web, ana.email)
    assert (await post_deposit(web, "10", "x")).status_code == 422
    assert await balance(client, ana.token) == 0


async def test_key_used_for_another_amount_moves_nothing(
    web: AsyncClient, client: AsyncClient
) -> None:
    """The answer was lost, the user changed the amount: do not guess which one they want."""
    ana = await user(client)
    await sign_in(web, ana.email)
    key = await key_of(web)
    await post_deposit(web, "10", key)
    r = await post_deposit(web, "20", key)
    assert r.status_code == 422
    assert alert_titles(r.text) == ["Check your activity first"]
    assert "+R$ 10,00" in r.text  # the fresh statement shows what already happened
    assert field(r.text, "idempotency_key")["value"] not in (key, "", None)
    assert await balance(client, ana.token) == 1_000


async def test_session_lost_before_the_deposit(web: AsyncClient, client: AsyncClient) -> None:
    ana = await user(client)
    await sign_in(web, ana.email)
    key = await key_of(web)
    await client.post("/logout", headers={"Origin": "http://test", "Cookie": cookie_of(web)})
    r = await post_deposit(web, "10", key)
    assert r.headers["hx-redirect"] == "/login?ended=1"
    assert await balance(client, ana.token) == 0


async def test_unexpected_failure_keeps_the_key(
    web: AsyncClient, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await user(client)
    await sign_in(web, ana.email)
    key = await key_of(web)

    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    with monkeypatch.context() as m:
        m.setattr(wallet_service, "deposit", broken)
        r = await post_deposit(web, "10", key)
    assert r.status_code == 500
    assert alert_titles(r.text) == ["We could not confirm this deposit"]
    assert "secret detail" not in r.text
    assert field(r.text, "idempotency_key")["value"] == key
    assert (await post_deposit(web, "10", key)).status_code == 200
    assert await balance(client, ana.token) == 1_000


async def test_settle_reads_raised_and_replayed_refusals_alike(app: FastAPI) -> None:
    async def refuse(*_: object) -> DepositIn:
        raise InsufficientFunds

    async with app.state.sessionmaker() as s:
        user_id: UUID = (
            await s.execute(
                text(
                    "INSERT INTO users (name, email, password_hash)"
                    " VALUES ('Kal', 'kal@example.com', 'x') RETURNING id"
                )
            )
        ).scalar_one()
        await s.commit()
    scope = {"type": "http", "method": "POST", "path": "/x", "headers": [], "app": app}
    answers = [
        await settle(
            run_idempotent(
                Request(scope),
                user_id=user_id,
                key="settle-key-1",
                payload=DepositIn(amount_cents=100),
                status_code=201,
                operation=refuse,
            )
        )
        for _ in range(2)
    ]
    assert [(a.status, a.code) for a in answers] == [(422, "insufficient_funds")] * 2


async def test_settle_reads_retry_after_and_hides_crashes() -> None:
    class Busy(AppError):
        status, code = 409, "busy"
        default_headers = {"Retry-After": "7"}  # noqa: RUF012

    async def fail(exc: Exception) -> None:
        raise exc

    assert await settle(fail(Busy())) == Outcome(409, "busy", {}, 7)  # type: ignore[arg-type]
    crash = await settle(fail(RuntimeError("secret")))  # type: ignore[arg-type]
    assert crash == Outcome(500, "internal_error", {}, None)


async def test_deposit_is_reported_even_if_the_page_cannot_refresh(
    web: AsyncClient, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await user(client)
    await sign_in(web, ana.email)
    key = await key_of(web)

    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    with monkeypatch.context() as m:
        m.setattr(home, "statement_page", broken)
        r = await post_deposit(web, "10", key)
    assert r.status_code == 200
    assert "R$ 10,00 added to your balance." in r.text
    assert "Reload the page" in r.text
    assert "secret detail" not in r.text
    assert field(r.text, "idempotency_key")["value"] not in (key, "", None)
    assert await balance(client, ana.token) == 1_000


async def test_only_deliberate_answers_are_marked(
    web: AsyncClient, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(web, (await user(client)).email)
    key = await key_of(web)
    for amount in ("10,5", "10", "20"):  # field error, done, key already used
        assert ANSWER in (await post_deposit(web, amount, key)).headers

    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(auth, "session_user", broken)
    r = await post_deposit(web, "10", key)
    assert r.status_code == 500
    assert ANSWER not in r.headers
