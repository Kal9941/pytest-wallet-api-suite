"""What the database itself guarantees about currencies, rates, quotes and the house."""

from types import SimpleNamespace

import pytest
from alembic import command
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.conftest import new_container, prepare
from tests.factories import signup
from tests.integration.test_migrations import _sql

pytestmark = pytest.mark.integration

HOUSE = "SELECT string_agg(currency, ',' ORDER BY currency) FROM wallets WHERE user_id IS NULL"
QUOTE = text(
    "INSERT INTO quotes (user_id, from_currency, to_currency, from_cents, to_cents, rate_from,"
    " rate_to, remainder, expires_at)"
    " VALUES (:u, :f, :t, 10000, :to_cents, 1000000, 5432100, :rest, now())"
)


def test_v06_money_survives_the_upgrade() -> None:
    with new_container() as pg:
        cfg = prepare(pg)
        command.upgrade(cfg, "0004")
        _sql(
            pg,
            "WITH u AS (INSERT INTO users (name, email, password_hash)"
            " VALUES ('A', 'a@example.com', 'x'), ('B', 'b@example.com', 'x') RETURNING id),"
            " w AS (INSERT INTO wallets (user_id, balance_cents) SELECT id, 700 FROM u"
            " RETURNING id),"
            " t AS (INSERT INTO transfers (from_wallet_id, to_wallet_id, amount_cents, status,"
            " business_date) SELECT min(id::text)::uuid, max(id::text)::uuid, 300, 'completed',"
            " '2026-12-21' FROM w RETURNING id)"
            " INSERT INTO ledger_entries (wallet_id, type, amount_cents) SELECT id, 'deposit', 700"
            " FROM w",
        )
        before = _sql(pg, "SELECT string_agg(id::text, ',' ORDER BY id) FROM wallets")

        command.upgrade(cfg, "head")
        people = "FROM wallets WHERE user_id IS NOT NULL"
        assert (
            _sql(pg, f"SELECT string_agg(id::text, ',' ORDER BY id) {people} AND currency = 'BRL'")
            == before
        )
        assert _sql(pg, f"SELECT count(*), sum(balance_cents) {people}") == "6|1400"
        assert _sql(pg, "SELECT currency, amount_cents, brl_cents FROM transfers") == "BRL|300|300"
        assert _sql(pg, HOUSE) == "BRL,EUR,USD"

        command.downgrade(cfg, "0004")  # nothing but reais: it can go back
        assert _sql(pg, "SELECT count(*), sum(balance_cents) FROM wallets") == "2|1400"
        command.upgrade(cfg, "head")
        _sql(
            pg,
            "INSERT INTO ledger_entries (wallet_id, type, amount_cents)"
            f" SELECT id, 'deposit', 100 {people} AND currency = 'USD' LIMIT 1",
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
