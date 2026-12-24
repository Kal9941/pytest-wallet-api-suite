"""Transfer rows."""

from datetime import date
from uuid import UUID

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from wallet.core.money import Currency
from wallet.db.models import Transfer, User, Wallet


async def day_total(session: AsyncSession, user_id: UUID, day: date) -> int:
    """What this person sent on this São Paulo business day, in cents of real, over all their
    wallets (completed transfers only)."""
    total = await session.scalar(
        select(func.coalesce(func.sum(Transfer.brl_cents), 0)).where(
            Transfer.from_wallet_id.in_(select(Wallet.id).where(Wallet.user_id == user_id)),
            Transfer.business_date == day,
            Transfer.status == "completed",
        )
    )
    return int(total or 0)


async def has_completed(session: AsyncSession, from_user_id: UUID, to_user_id: UUID) -> bool:
    """Whether this person has already paid that one, in any currency."""
    found = await session.scalar(
        select(
            exists().where(
                Transfer.from_wallet_id.in_(
                    select(Wallet.id).where(Wallet.user_id == from_user_id)
                ),
                Transfer.to_wallet_id.in_(select(Wallet.id).where(Wallet.user_id == to_user_id)),
                Transfer.status == "completed",
            )
        )
    )
    return bool(found)


async def add_transfer(
    session: AsyncSession,
    *,
    from_wallet_id: UUID,
    to_wallet_id: UUID,
    currency: Currency,
    amount_cents: int,
    brl_cents: int,
    description: str | None,
    business_date: date,
) -> Transfer:
    row = Transfer(
        from_wallet_id=from_wallet_id,
        to_wallet_id=to_wallet_id,
        currency=currency,
        amount_cents=amount_cents,
        brl_cents=brl_cents,
        description=description,
        status="completed",
        business_date=business_date,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return row


async def get_visible(
    session: AsyncSession, transfer_id: UUID, user_id: UUID
) -> tuple[Transfer, User, User] | None:
    """The transfer with its sender and receiver, only if this person is one of the two.

    Ownership is part of the query, so a stranger's id and a missing id take the same path.
    """
    from_wallet, to_wallet = aliased(Wallet), aliased(Wallet)
    sender, receiver = aliased(User), aliased(User)
    row = (
        await session.execute(
            select(Transfer, sender, receiver)
            .join(from_wallet, from_wallet.id == Transfer.from_wallet_id)
            .join(sender, sender.id == from_wallet.user_id)
            .join(to_wallet, to_wallet.id == Transfer.to_wallet_id)
            .join(receiver, receiver.id == to_wallet.user_id)
            .where(
                Transfer.id == transfer_id,
                or_(sender.id == user_id, receiver.id == user_id),
            )
        )
    ).one_or_none()
    return None if row is None else (row[0], row[1], row[2])
