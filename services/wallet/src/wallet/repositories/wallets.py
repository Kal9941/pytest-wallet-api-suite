"""Wallet balances, ledger entries and key resolution."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.core.money import Currency
from wallet.db.models import Key, LedgerEntry, User, Wallet


async def get_by_user(
    session: AsyncSession, user_id: UUID, currency: Currency = "BRL"
) -> Wallet | None:
    return await session.scalar(
        select(Wallet).where(Wallet.user_id == user_id, Wallet.currency == currency)
    )


async def all_of_user(session: AsyncSession, user_id: UUID) -> dict[Currency, Wallet]:
    rows = await session.scalars(select(Wallet).where(Wallet.user_id == user_id))
    return {w.currency: w for w in rows}


async def house(session: AsyncSession, currency: Currency) -> UUID:
    """The wallet on the other side of every conversion. It has no owner and no balance."""
    found: UUID = (
        await session.scalars(
            select(Wallet.id).where(Wallet.user_id.is_(None), Wallet.currency == currency)
        )
    ).one()
    return found


async def lock(session: AsyncSession, wallet_ids: Sequence[UUID]) -> dict[UUID, Wallet]:
    """Lock the wallets ``FOR UPDATE`` in id order: every transfer takes locks in the same
    order, so two crossed transfers (A→B, B→A) wait for each other instead of deadlocking."""
    rows = await session.scalars(
        select(Wallet)
        .where(Wallet.id.in_(wallet_ids))
        .order_by(Wallet.id)
        .with_for_update()
        # Overwrite wallets already in the session: the checks must see the locked row.
        .execution_options(populate_existing=True)
    )
    return {w.id: w for w in rows}


async def add_to_balance(session: AsyncSession, wallet_id: UUID, delta_cents: int) -> int:
    """Atomic ``balance += delta``; the DB CHECK rejects a negative result."""
    new_balance: int | None = await session.scalar(
        update(Wallet)
        .where(Wallet.id == wallet_id)
        .values(balance_cents=Wallet.balance_cents + delta_cents)
        .returning(Wallet.balance_cents)
    )
    if new_balance is None:
        raise LookupError(f"wallet {wallet_id} not found")
    return new_balance


async def add_entry(
    session: AsyncSession,
    *,
    wallet_id: UUID,
    entry_type: str,
    amount_cents: int,
    transfer_id: UUID | None = None,
    conversion_id: UUID | None = None,
    description: str | None = None,
) -> UUID:
    entry = LedgerEntry(
        wallet_id=wallet_id,
        type=entry_type,
        amount_cents=amount_cents,
        transfer_id=transfer_id,
        conversion_id=conversion_id,
        description=description,
    )
    session.add(entry)
    await session.flush()
    return entry.id


async def owner_of_key(session: AsyncSession, key_type: str, value: str) -> User | None:
    return await session.scalar(
        select(User)
        .join(Key, Key.user_id == User.id)
        .where(Key.type == key_type, Key.value == value)
    )
