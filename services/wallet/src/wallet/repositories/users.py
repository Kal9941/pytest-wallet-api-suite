"""Users, their wallets and their keys."""

from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.core.money import CURRENCIES
from wallet.db.models import Key, User, Wallet


async def add_user(session: AsyncSession, name: str, email: str, password_hash: str) -> User:
    user = User(name=name, email=email, password_hash=password_hash)
    session.add(user)
    await session.flush()
    return user


async def add_wallets(session: AsyncSession, user_id: UUID) -> None:
    """One per currency, from the start: nobody has to open one to be paid in it."""
    session.add_all(Wallet(user_id=user_id, currency=currency) for currency in CURRENCIES)
    await session.flush()


async def add_key(session: AsyncSession, user_id: UUID, key_type: str, value: str) -> None:
    session.add(Key(user_id=user_id, type=key_type, value=value))
    await session.flush()


async def get_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(User.email == email))


async def get_by_id(session: AsyncSession, user_id: UUID) -> User | None:
    return await session.get(User, user_id)


async def list_keys(session: AsyncSession, user_id: UUID) -> list[Key]:
    order = case((Key.type == "email", 0), else_=1)
    rows = await session.scalars(select(Key).where(Key.user_id == user_id).order_by(order))
    return list(rows)
