"""Transfers: key resolution, guards and the double ledger write, in one transaction.

Race-safety (row locks, parallel tests) is v0.2; in v0.1 the atomic UPDATE plus the
``balance_cents >= 0`` CHECK guarantee that a balance can never go negative.
"""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import InsufficientFunds, KeyNotFound, SelfTransfer
from wallet.core.clock import SystemClock, business_date
from wallet.core.keys import classify_key, mask_email
from wallet.repositories import transfers, wallets
from wallet.schemas.transfers import TransferIn, TransferOut
from wallet.schemas.wallet import KeyOwnerOut
from wallet.services.wallet import wallet_of


async def transfer(session: AsyncSession, sender_id: UUID, data: TransferIn) -> TransferOut:
    sender_wallet = await wallet_of(session, sender_id)
    key_type, value = classify_key(data.to_key)
    receiver = await wallets.owner_of_key(session, key_type, value)
    if receiver is None:
        raise KeyNotFound
    if receiver.id == sender_id:
        raise SelfTransfer
    receiver_wallet = await wallet_of(session, receiver.id)
    to = KeyOwnerOut(name=receiver.name, masked_email=mask_email(receiver.email))

    try:
        new_balance = await wallets.add_to_balance(session, sender_wallet.id, -data.amount_cents)
    except IntegrityError as exc:
        await session.rollback()
        raise InsufficientFunds from exc
    await wallets.add_to_balance(session, receiver_wallet.id, data.amount_cents)
    row = await transfers.add_transfer(
        session,
        from_wallet_id=sender_wallet.id,
        to_wallet_id=receiver_wallet.id,
        amount_cents=data.amount_cents,
        description=data.description,
        business_date=business_date(SystemClock().now()),  # Task 4 passes the app clock
    )
    for wallet_id, entry_type, amount in (
        (sender_wallet.id, "transfer_out", -data.amount_cents),
        (receiver_wallet.id, "transfer_in", data.amount_cents),
    ):
        await wallets.add_entry(
            session,
            wallet_id=wallet_id,
            entry_type=entry_type,
            amount_cents=amount,
            transfer_id=row.id,
            description=data.description,
        )
    await session.commit()
    return TransferOut(
        id=row.id,
        amount_cents=row.amount_cents,
        to=to,
        balance_cents=new_balance,
        status="completed",
        created_at=row.created_at,
    )
