"""Statement route (cursor pagination, stable under inserts)."""

from typing import Annotated

from fastapi import APIRouter, Query

from wallet.api.deps import SessionDep, UserIdDep
from wallet.api.errors import InvalidCursor
from wallet.api.openapi import problem_response, receipt_link, unauthorized
from wallet.core.cursor import Cursor, InvalidCursorError, decode_cursor, encode_cursor
from wallet.core.keys import mask_email
from wallet.repositories import statement
from wallet.schemas.statement import EntryOut, StatementOut
from wallet.schemas.wallet import KeyOwnerOut
from wallet.services.wallet import wallet_of

MAX_CURSOR_LENGTH = 200

router = APIRouter(prefix="/v1/wallet")


@router.get(
    "/statement",
    responses={
        200: {"links": receipt_link("$response.body#/items/0/transfer_id")},
        **unauthorized(),
        422: problem_response("`validation_error` or `invalid_cursor`."),
    },
)
async def get_statement(
    user_id: UserIdDep,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
) -> StatementOut:
    if cursor is not None and len(cursor) > MAX_CURSOR_LENGTH:
        raise InvalidCursor
    try:
        after = decode_cursor(cursor) if cursor is not None else None
    except InvalidCursorError as exc:
        raise InvalidCursor from exc
    wallet = await wallet_of(session, user_id)
    rows = await statement.page(session, wallet.id, limit, after)
    items = [
        EntryOut(
            id=entry.id,
            type=entry.type,
            amount_cents=entry.amount_cents,
            created_at=entry.created_at,
            transfer_id=entry.transfer_id,
            description=entry.description,
            counterparty=KeyOwnerOut(name=name, masked_email=mask_email(email)) if name else None,
        )
        for entry, name, email in rows[:limit]
    ]
    next_cursor = None
    if len(rows) > limit:
        last = items[-1]
        next_cursor = encode_cursor(Cursor(last.created_at, last.id))
    return StatementOut(items=items, next_cursor=next_cursor)
