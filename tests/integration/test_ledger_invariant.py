import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import deposit, transfer, user

pytestmark = pytest.mark.integration

MISMATCHES = text(
    "SELECT w.id FROM wallets w LEFT JOIN ledger_entries e ON e.wallet_id = w.id"
    " GROUP BY w.id, w.balance_cents HAVING w.balance_cents <> COALESCE(SUM(e.amount_cents), 0)"
)


async def test_balance_equals_ledger_sum_after_deposits(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    u = await user(client)
    for amount in (100, 2_500, 999_999, 1_000_000, 123):
        await deposit(client, u.token, amount)
    async with owner_engine.connect() as c:
        assert (await c.execute(MISMATCHES)).all() == []
        total = (await c.execute(text("SELECT SUM(balance_cents) FROM wallets"))).scalar_one()
    assert total == 100 + 2_500 + 999_999 + 1_000_000 + 123


async def test_balance_equals_ledger_sum_after_mixed_sequence(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    a, b, c = await user(client), await user(client), await user(client)
    await deposit(client, a.token, 10_000)
    await deposit(client, b.token, 5_000)
    moves = [(a, b, 1_000), (b, c, 4_000), (c, a, 2_500), (a, c, 3_000), (b, a, 9_999), (c, b, 1)]
    statuses = [(await transfer(client, s.token, r.email, n)).status_code for s, r, n in moves]
    assert statuses == [201, 201, 201, 201, 422, 201]  # b cannot cover 9_999
    async with owner_engine.connect() as conn:
        assert (await conn.execute(MISMATCHES)).all() == []
        total = (await conn.execute(text("SELECT SUM(balance_cents) FROM wallets"))).scalar_one()
        pairs = (
            await conn.execute(
                text("SELECT count(*) FROM ledger_entries WHERE transfer_id IS NOT NULL")
            )
        ).scalar_one()
    assert total == 15_000
    assert pairs == 2 * 5
