"""Exchange rates."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.core.money import Currency
from wallet.db.models import FxRate


async def current_rate(session: AsyncSession, currency: Currency, now: datetime) -> int:
    """The newest rate already valid at ``now``, in ``brl_micros``."""
    found: int = (
        await session.scalars(
            select(FxRate.brl_micros)
            .where(FxRate.currency == currency, FxRate.valid_from <= now)
            .order_by(FxRate.valid_from.desc())
            .limit(1)
        )
    ).one()
    return found
