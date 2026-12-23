"""Quotes and conversions between the wallets of one person.

A quote stores the amounts, not only the rate: the conversion writes exactly what was shown.
Money never changes currency by itself. The person gives one currency to the house and gets the
other from it, so each currency still adds up on its own.
"""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import (
    AmountTooSmall,
    InsufficientFunds,
    QuoteExpired,
    QuoteNotFound,
    QuoteUsed,
    SameCurrency,
    Unauthorized,
)
from wallet.core.config import Settings
from wallet.core.fx import convert as convert_cents
from wallet.core.fx import rate_text
from wallet.db.errors import UNIQUE_VIOLATION, sqlstate
from wallet.db.models import Quote
from wallet.repositories import fx, wallets
from wallet.schemas.fx import ConversionOut, QuoteIn, QuoteOut
from wallet.schemas.wallet import BalanceOut
from wallet.services import rate_limit
from wallet.services.wallet import wallet_of


async def create_quote(
    session: AsyncSession, user_id: UUID, data: QuoteIn, *, now: datetime, settings: Settings
) -> QuoteOut:
    await wallet_of(session, user_id)  # a deleted user's token must not get prices
    await rate_limit.enforce(
        session, rate_limit.quote_bucket(user_id), rate_limit.quote_policy(settings), now
    )
    if data.from_currency == data.to_currency:
        raise SameCurrency
    rate_from = await fx.current_rate(session, data.from_currency, now)
    rate_to = await fx.current_rate(session, data.to_currency, now)
    result = convert_cents(data.amount_cents, rate_from, rate_to)
    if result.to_cents == 0:
        raise AmountTooSmall
    row = Quote(
        user_id=user_id,
        from_currency=data.from_currency,
        to_currency=data.to_currency,
        from_cents=data.amount_cents,
        to_cents=result.to_cents,
        rate_from=rate_from,
        rate_to=rate_to,
        remainder=result.remainder,
        expires_at=now + timedelta(seconds=settings.quote_ttl_seconds),
    )
    session.add(row)
    await session.commit()
    return _shown(row)


def _shown(row: Quote) -> QuoteOut:
    return QuoteOut(
        id=row.id,
        from_currency=row.from_currency,
        to_currency=row.to_currency,
        from_cents=row.from_cents,
        to_cents=row.to_cents,
        rate=rate_text(row.rate_from, row.rate_to),
        expires_at=row.expires_at,
    )


async def quote_of(session: AsyncSession, user_id: UUID, quote_id: UUID) -> QuoteOut:
    row = await fx.quote_of(session, quote_id, user_id)
    if row is None:
        raise QuoteNotFound
    return _shown(row)


async def convert(
    session: AsyncSession, user_id: UUID, quote_id: UUID, *, now: datetime
) -> ConversionOut:
    """No commit: the caller commits together with the idempotency record."""
    owned = await wallets.all_of_user(session, user_id)
    if not owned:
        raise Unauthorized
    quote = await fx.quote_of(session, quote_id, user_id)
    if quote is None:
        raise QuoteNotFound
    if await fx.is_used(session, quote.id):
        raise QuoteUsed
    if now >= quote.expires_at:
        raise QuoteExpired

    source, target = owned[quote.from_currency], owned[quote.to_currency]
    locked = await wallets.lock(session, [source.id, target.id])
    # Before the balance: a request that lost the race for this quote must hear that it was
    # used, not that the money it already converted is missing.
    try:
        conversion = await fx.add_conversion(session, quote.id)
    except IntegrityError as exc:
        if sqlstate(exc) == UNIQUE_VIOLATION:
            raise QuoteUsed from exc
        raise
    if quote.from_cents > locked[source.id].balance_cents:
        raise InsufficientFunds

    given = await wallets.add_to_balance(session, source.id, -quote.from_cents)
    received = await wallets.add_to_balance(session, target.id, quote.to_cents)
    for wallet_id, entry_type, amount in (
        (source.id, "convert_out", -quote.from_cents),
        (await wallets.house(session, quote.from_currency), "convert_in", quote.from_cents),
        (await wallets.house(session, quote.to_currency), "convert_out", -quote.to_cents),
        (target.id, "convert_in", quote.to_cents),
    ):
        await wallets.add_entry(
            session,
            wallet_id=wallet_id,
            entry_type=entry_type,
            amount_cents=amount,
            conversion_id=conversion.id,
        )
    return ConversionOut(
        id=conversion.id,
        from_currency=quote.from_currency,
        to_currency=quote.to_currency,
        from_cents=quote.from_cents,
        to_cents=quote.to_cents,
        balances=[
            BalanceOut(currency=quote.from_currency, balance_cents=given),
            BalanceOut(currency=quote.to_currency, balance_cents=received),
        ],
        created_at=conversion.created_at,
    )
