"""What the database itself guarantees about currencies, rates, quotes and the house."""

import asyncio
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from alembic import command
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import new_container, prepare, settings_for
from tests.factories import signup
from tests.fakes import FakeAntifraud
from tests.integration.test_migrations import _sql
from wallet.core.config import Settings
from wallet.core.security import create_access_token
from wallet.main import create_app

pytestmark = pytest.mark.integration

HOUSE = "SELECT string_agg(currency, ',' ORDER BY currency) FROM wallets WHERE user_id IS NULL"
QUOTE = text(
    "INSERT INTO quotes (user_id, from_currency, to_currency, from_cents, to_cents, rate_from,"
    " rate_to, remainder, expires_at)"
    " VALUES (:u, :f, :t, 10000, :to_cents, 1000000, 5432100, :rest, now())"
)


ANA, BIA = UUID(int=1), UUID(int=2)
SENT = UUID(int=3)
V06_MONEY = f"""
INSERT INTO users (id, name, email, password_hash) VALUES
  ('{ANA}', 'Ana', 'ana@example.com', 'x'), ('{BIA}', 'Bia', 'bia@example.com', 'x');
INSERT INTO wallets (id, user_id, balance_cents) VALUES ('{ANA}', '{ANA}', 700),
  ('{BIA}', '{BIA}', 300);
INSERT INTO transfers (id, from_wallet_id, to_wallet_id, amount_cents, status, business_date)
  VALUES ('{SENT}', '{ANA}', '{BIA}', 300, 'completed', '2026-12-21');
INSERT INTO ledger_entries (wallet_id, type, amount_cents, transfer_id) VALUES
  ('{ANA}', 'deposit', 1000, NULL), ('{ANA}', 'transfer_out', -300, '{SENT}'),
  ('{BIA}', 'transfer_in', 300, '{SENT}');
"""  # noqa: S608


async def read(settings: Settings, person: UUID) -> tuple[Any, Any, Any]:
    """Wallet, statement and receipt, as the person sees them through today's API."""
    app = create_app(settings, antifraud=FakeAntifraud())
    headers = {"Authorization": f"Bearer {create_access_token(person, settings)}"}
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        answers = [
            await c.get(path, headers=headers)
            for path in ("/v1/wallet", "/v1/wallet/statement", f"/v1/transfers/{SENT}")
        ]
    assert [r.status_code for r in answers] == [200, 200, 200]
    wallet, statement, receipt = (r.json() for r in answers)
    return wallet, statement, receipt


def test_v06_money_survives_the_upgrade() -> None:
    with new_container() as pg:
        cfg = prepare(pg)
        command.upgrade(cfg, "0004")
        _sql(pg, V06_MONEY)

        command.upgrade(cfg, "head")
        for person, reais, entries, direction in (
            (ANA, 700, {1000, -300}, "sent"),
            (BIA, 300, {300}, "received"),
        ):
            wallet, statement, receipt = asyncio.run(read(settings_for(pg), person))
            assert wallet["balance_cents"] == reais
            assert {b["currency"]: b["balance_cents"] for b in wallet["balances"]} == {
                "BRL": reais,
                "USD": 0,
                "EUR": 0,
            }
            assert {e["amount_cents"] for e in statement["items"]} == entries
            assert (receipt["amount_cents"], receipt["currency"]) == (300, "BRL")
            assert receipt["direction"] == direction
        assert _sql(pg, "SELECT currency, amount_cents, brl_cents FROM transfers") == "BRL|300|300"
        assert _sql(pg, HOUSE) == "BRL,EUR,USD"

        command.downgrade(cfg, "0004")  # nothing but reais: it can go back
        assert _sql(pg, "SELECT count(*), sum(balance_cents) FROM wallets") == "2|1000"
        command.upgrade(cfg, "head")
        _sql(
            pg,
            "INSERT INTO ledger_entries (wallet_id, type, amount_cents)"
            " SELECT id, 'deposit', 100 FROM wallets WHERE currency = 'USD'"
            " AND user_id = (SELECT id FROM users WHERE name = 'Ana')",
        )
        with pytest.raises(RuntimeError, match="other currencies"):
            command.downgrade(cfg, "0004")
        assert _sql(pg, HOUSE) == "BRL,EUR,USD"


async def test_signup_creates_three_empty_wallets(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    person = await signup(client)
    async with owner_engine.connect() as c:
        rows = await c.execute(
            text("SELECT currency, balance_cents FROM wallets WHERE user_id = :u ORDER BY 1"),
            {"u": person["id"]},
        )
        assert [tuple(r) for r in rows] == [("BRL", 0), ("EUR", 0), ("USD", 0)]


async def refused(engine: AsyncEngine, statement: str, constraint: str, **values: object) -> None:
    with pytest.raises(IntegrityError, match=constraint):
        async with engine.begin() as c:
            await c.execute(text(statement), values)


async def test_one_wallet_per_person_and_currency(
    owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    again = "INSERT INTO wallets (user_id, currency) VALUES (:u, 'BRL')"
    await refused(owner_engine, again, "wallets_user_currency", u=user_with_wallet.user_id)
    house = "INSERT INTO wallets (user_id, currency, balance_cents) VALUES (NULL, 'USD', NULL)"
    await refused(owner_engine, house, "wallets_house_currency")


async def test_a_wallet_has_a_person_and_a_balance_or_neither(
    owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    for statement in (
        "UPDATE wallets SET balance_cents = NULL WHERE user_id = :u",
        "UPDATE wallets SET balance_cents = 1 WHERE user_id IS NULL AND CAST(:u AS uuid) = :u",
    ):
        await refused(
            owner_engine, statement, "wallets_person_or_house", u=user_with_wallet.user_id
        )


async def test_an_unknown_currency_is_refused(
    owner_engine: AsyncEngine, user_with_wallet: SimpleNamespace
) -> None:
    statement = "INSERT INTO wallets (user_id, currency) VALUES (:u, 'JPY')"
    await refused(owner_engine, statement, "wallets_currency", u=user_with_wallet.user_id)


@pytest.mark.parametrize(
    ("to_cents", "rest", "to_currency", "constraint"),
    [
        (1841, 4_936_000, "USD", "quotes_adds_up"),
        (1839, 10_368_100, "USD", "quotes_adds_up"),  # exact, but it kept a whole cent
        (1840, 4_936_000, "BRL", "quotes_two_currencies"),
    ],
)
async def test_a_quote_that_does_not_add_up_is_refused(
    owner_engine: AsyncEngine,
    user_with_wallet: SimpleNamespace,
    to_cents: int,
    rest: int,
    to_currency: str,
    constraint: str,
) -> None:
    good = {"u": user_with_wallet.user_id, "f": "BRL", "t": "USD", "to_cents": 1840}
    async with owner_engine.begin() as c:
        await c.execute(QUOTE, good | {"rest": 4_936_000})
    with pytest.raises(IntegrityError, match=constraint):
        async with owner_engine.begin() as c:
            await c.execute(QUOTE, good | {"to_cents": to_cents, "rest": rest, "t": to_currency})


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO fx_rates (currency, brl_micros, valid_from) VALUES ('USD', 1, now())",
        "UPDATE fx_rates SET brl_micros = 1",
        "DELETE FROM fx_rates",
        "UPDATE quotes SET to_cents = 1",
        "DELETE FROM quotes",
        "UPDATE conversions SET created_at = now()",
        "DELETE FROM conversions",
    ],
)
async def test_app_role_cannot_rewrite_prices_or_conversions(
    app_engine: AsyncEngine, statement: str
) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        async with app_engine.begin() as c:
            await c.execute(text(statement))
