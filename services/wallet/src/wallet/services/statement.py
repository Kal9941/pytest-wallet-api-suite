"""The wallet statement: one keyset page, newest first, with masked counterparties."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import InvalidCursor
from wallet.core.cursor import Cursor, InvalidCursorError, decode_cursor, encode_cursor
from wallet.core.fx import rate_text
from wallet.core.keys import mask_email
from wallet.core.money import Currency
from wallet.repositories import statement
from wallet.schemas.statement import ConversionSides, EntryOut, StatementOut
from wallet.schemas.wallet import KeyOwnerOut
from wallet.services.wallet import wallet_of

MAX_CURSOR_LENGTH = 200


async def statement_page(
    session: AsyncSession,
    user_id: UUID,
    *,
    limit: int,
    cursor: str | None,
    currency: Currency = "BRL",
) -> StatementOut:
    if cursor is not None and len(cursor) > MAX_CURSOR_LENGTH:
        raise InvalidCursor
    try:
        after = decode_cursor(cursor) if cursor is not None else None
    except InvalidCursorError as exc:
        raise InvalidCursor from exc
    wallet = await wallet_of(session, user_id, currency)
    rows = await statement.page(session, wallet.id, limit, after)
    items = [
        EntryOut(
            id=entry.id,
            type=entry.type,
            currency=currency,
            amount_cents=entry.amount_cents,
            created_at=entry.created_at,
            transfer_id=entry.transfer_id,
            description=entry.description,
            counterparty=KeyOwnerOut(name=name, masked_email=mask_email(email)) if name else None,
            conversion=None
            if quote is None
            else ConversionSides(
                from_currency=quote.from_currency,
                from_cents=quote.from_cents,
                to_currency=quote.to_currency,
                to_cents=quote.to_cents,
                rate=rate_text(quote.rate_from, quote.rate_to),
            ),
        )
        for entry, name, email, quote in rows[:limit]
    ]
    next_cursor = None
    if len(rows) > limit:
        last = items[-1]
        next_cursor = encode_cursor(Cursor(last.created_at, last.id))
    return StatementOut(items=items, next_cursor=next_cursor)
