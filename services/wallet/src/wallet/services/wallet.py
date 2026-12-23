"""Balance, deposits and key lookup."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import KeyNotFound, Unauthorized
from wallet.core.keys import classify_key, mask_email
from wallet.core.money import CURRENCIES, Currency
from wallet.db.models import Wallet
from wallet.repositories import wallets
from wallet.schemas.wallet import BalanceOut, DepositOut, KeyOwnerOut, WalletOut


async def wallet_of(session: AsyncSession, user_id: UUID, currency: Currency = "BRL") -> Wallet:
    wallet = await wallets.get_by_user(session, user_id, currency)
    if wallet is None:
        raise Unauthorized
    return wallet


async def balances(session: AsyncSession, user_id: UUID) -> WalletOut:
    owned = await wallets.all_of_user(session, user_id)
    if not owned:
        raise Unauthorized
    return WalletOut(
        balance_cents=owned["BRL"].balance_cents,
        balances=[
            BalanceOut(currency=currency, balance_cents=owned[currency].balance_cents)
            for currency in CURRENCIES
        ],
    )


async def deposit(
    session: AsyncSession, user_id: UUID, amount_cents: int, currency: Currency = "BRL"
) -> DepositOut:
    wallet = await wallet_of(session, user_id, currency)
    new_balance = await wallets.add_to_balance(session, wallet.id, amount_cents)
    entry_id = await wallets.add_entry(
        session, wallet_id=wallet.id, entry_type="deposit", amount_cents=amount_cents
    )
    # No commit: the caller commits together with the idempotency record.
    return DepositOut(entry_id=entry_id, currency=currency, balance_cents=new_balance)


async def lookup_key(session: AsyncSession, raw_key: str) -> KeyOwnerOut:
    key_type, value = classify_key(raw_key)
    owner = await wallets.owner_of_key(session, key_type, value)
    if owner is None:
        raise KeyNotFound
    return KeyOwnerOut(name=owner.name, masked_email=mask_email(owner.email))
