"""Keyset-paginated ledger query, with the other person or the quote behind each entry."""

from typing import Any
from uuid import UUID

from sqlalchemy import case, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from wallet.core.cursor import Cursor
from wallet.db.models import Conversion, LedgerEntry, Quote, Transfer, User, Wallet


async def page(
    session: AsyncSession, wallet_id: UUID, limit: int, after: Cursor | None
) -> list[Any]:
    """Return up to ``limit + 1`` rows, newest first, strictly older than ``after``."""
    other_wallet = aliased(Wallet)
    other_wallet_id = case(
        (LedgerEntry.type == "transfer_out", Transfer.to_wallet_id),
        else_=Transfer.from_wallet_id,
    )
    query = (
        select(LedgerEntry, User.name, User.email, Quote)
        .outerjoin(Transfer, Transfer.id == LedgerEntry.transfer_id)
        .outerjoin(other_wallet, other_wallet.id == other_wallet_id)
        .outerjoin(User, User.id == other_wallet.user_id)
        .outerjoin(Conversion, Conversion.id == LedgerEntry.conversion_id)
        .outerjoin(Quote, Quote.id == Conversion.quote_id)
        .where(LedgerEntry.wallet_id == wallet_id)
        .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
        .limit(limit + 1)
    )
    if after is not None:
        query = query.where(
            tuple_(LedgerEntry.created_at, LedgerEntry.id) < tuple_(after.created_at, after.id)
        )
    return list((await session.execute(query)).all())
