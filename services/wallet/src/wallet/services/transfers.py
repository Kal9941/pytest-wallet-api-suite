"""Transfers: key resolution, antifraud, guards and the double ledger write.

The antifraud service is asked with no transaction open and no row locked: while it thinks,
nobody else waits. Everything after its approval happens in one transaction.

Every wallet of the sender and the receiver's one are locked in id order before anything is
checked. The daily limit adds up all currencies, so one wallet would not be enough: two
transfers in different currencies would each see room for itself. Crossed transfers cannot
deadlock. The ``balance_cents >= 0`` CHECK stays as the last guard. The caller commits.
"""

import logging
from datetime import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import (
    DailyLimitExceeded,
    InsufficientFunds,
    KeyNotFound,
    SelfTransfer,
    TransferDenied,
    TransferNotFound,
    Unauthorized,
)
from wallet.clients.antifraud import Antifraud, TransferFacts
from wallet.core.clock import business_date
from wallet.core.config import Settings
from wallet.core.fx import brl_equivalent
from wallet.core.keys import classify_key, mask_email
from wallet.repositories import fx, transfers, users, wallets
from wallet.schemas.transfers import ReceiptOut, TransferIn, TransferOut
from wallet.schemas.wallet import KeyOwnerOut
from wallet.services.wallet import wallet_of

logger = logging.getLogger("wallet")


async def transfer(
    session: AsyncSession,
    sender_id: UUID,
    data: TransferIn,
    *,
    now: datetime,
    settings: Settings,
    antifraud: Antifraud,
) -> TransferOut:
    sender_wallets = await wallets.all_of_user(session, sender_id)
    sender = await users.get_by_id(session, sender_id)
    if sender is None or not sender_wallets:
        raise Unauthorized
    sender_wallet = sender_wallets[data.currency]
    key_type, value = classify_key(data.to_key)
    receiver = await wallets.owner_of_key(session, key_type, value)
    if receiver is None:
        raise KeyNotFound
    if receiver.id == sender_id:
        raise SelfTransfer
    receiver_wallet = await wallet_of(session, receiver.id, data.currency)
    to = KeyOwnerOut(name=receiver.name, masked_email=mask_email(receiver.email))

    rate = await fx.current_rate(session, data.currency, now)
    brl_cents = brl_equivalent(data.amount_cents, rate)
    facts = TransferFacts(
        amount_cents=brl_cents,
        # The database sets created_at: its clock may be slightly ahead of ours.
        account_age_seconds=max(0, int((now - sender.created_at).total_seconds())),
        first_transfer_to_recipient=not await transfers.has_completed(
            session, sender_id, receiver.id
        ),
    )
    # Ends the read transaction; nothing was written yet. Not a rollback: that would expire
    # the rows loaded above.
    await session.commit()
    assessment = await antifraud.assess(facts)
    if not assessment.approved:
        logger.warning(
            "transfer denied: user=%s reasons=%s", sender_id, ",".join(assessment.reasons)
        )
        raise TransferDenied

    locked = await wallets.lock(
        session, [*(w.id for w in sender_wallets.values()), receiver_wallet.id]
    )
    if data.amount_cents > locked[sender_wallet.id].balance_cents:
        raise InsufficientFunds
    today = business_date(now)
    # Read under the sender's locks: parallel transfers of one sender are serialized here.
    if await transfers.day_total(session, sender_id, today) + brl_cents > (
        settings.daily_transfer_limit_cents
    ):
        raise DailyLimitExceeded

    try:
        new_balance = await wallets.add_to_balance(session, sender_wallet.id, -data.amount_cents)
    except IntegrityError as exc:  # last guard (defense in depth) behind the locked check
        raise InsufficientFunds from exc
    await wallets.add_to_balance(session, receiver_wallet.id, data.amount_cents)
    row = await transfers.add_transfer(
        session,
        from_wallet_id=sender_wallet.id,
        to_wallet_id=receiver_wallet.id,
        currency=data.currency,
        amount_cents=data.amount_cents,
        brl_cents=brl_cents,
        description=data.description,
        business_date=today,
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
    return TransferOut(
        id=row.id,
        currency=row.currency,
        amount_cents=row.amount_cents,
        to=to,
        balance_cents=new_balance,
        status="completed",
        created_at=row.created_at,
    )


async def receipt(session: AsyncSession, user_id: UUID, transfer_id: UUID) -> ReceiptOut:
    await wallet_of(session, user_id)  # a deleted user's token must not read receipts
    found = await transfers.get_visible(session, transfer_id, user_id)
    if found is None:
        raise TransferNotFound
    row, sender, receiver = found
    return ReceiptOut(
        id=row.id,
        currency=row.currency,
        amount_cents=row.amount_cents,
        description=row.description,
        status="completed",
        created_at=row.created_at,
        direction="sent" if sender.id == user_id else "received",
        from_=KeyOwnerOut(name=sender.name, masked_email=mask_email(sender.email)),
        to=KeyOwnerOut(name=receiver.name, masked_email=mask_email(receiver.email)),
    )
