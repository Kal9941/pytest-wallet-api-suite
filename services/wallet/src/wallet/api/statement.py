"""Statement route (cursor pagination, stable under inserts)."""

from typing import Annotated

from fastapi import APIRouter, Query

from wallet.api.deps import SessionDep, UserIdDep
from wallet.api.openapi import problem_response, receipt_link, unauthorized
from wallet.core.money import Currency
from wallet.schemas.statement import StatementOut
from wallet.services.statement import statement_page

router = APIRouter(prefix="/v1/wallet")


@router.get(
    "/statement",
    operation_id="get_statement",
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
    currency: Currency = "BRL",
) -> StatementOut:
    return await statement_page(session, user_id, limit=limit, cursor=cursor, currency=currency)
