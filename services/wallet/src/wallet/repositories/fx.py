"""Exchange rates, quotes and conversions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.core.money import Currency
from wallet.db.models import Conversion, FxRate, Quote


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


async def quote_of(session: AsyncSession, quote_id: UUID, user_id: UUID) -> Quote | None:
    """Ownership is part of the query: someone else's quote and a missing one look the same."""
    return await session.scalar(select(Quote).where(Quote.id == quote_id, Quote.user_id == user_id))


async def is_used(session: AsyncSession, quote_id: UUID) -> bool:
    return bool(await session.scalar(select(exists().where(Conversion.quote_id == quote_id))))


async def add_conversion(session: AsyncSession, quote_id: UUID) -> Conversion:
    """Raises ``IntegrityError`` when the quote was already used."""
    row = Conversion(quote_id=quote_id)
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row
