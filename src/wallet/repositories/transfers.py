"""Transfer rows."""

from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.db.models import Transfer


async def day_total(session: AsyncSession, from_wallet_id: UUID, day: date) -> int:
    """Cents sent by this wallet on this São Paulo business day (completed transfers only)."""
    total = await session.scalar(
        select(func.coalesce(func.sum(Transfer.amount_cents), 0)).where(
            Transfer.from_wallet_id == from_wallet_id,
            Transfer.business_date == day,
            Transfer.status == "completed",
        )
    )
    return int(total or 0)


async def add_transfer(
    session: AsyncSession,
    *,
    from_wallet_id: UUID,
    to_wallet_id: UUID,
    amount_cents: int,
    description: str | None,
    business_date: date,
) -> Transfer:
    row = Transfer(
        from_wallet_id=from_wallet_id,
        to_wallet_id=to_wallet_id,
        amount_cents=amount_cents,
        description=description,
        status="completed",
        business_date=business_date,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row
