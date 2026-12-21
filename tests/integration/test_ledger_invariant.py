import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import deposit, user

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
