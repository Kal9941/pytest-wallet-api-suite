"""Quote and conversion routes."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.deps import ClockDep, SessionDep, SettingsDep, UserIdDep
from wallet.api.idempotency import CONVERSION_RESPONSES, IdempotencyKeyDep, run_idempotent
from wallet.api.openapi import (
    bad_request,
    conversion_link,
    problem_response,
    rate_limited,
    unauthorized,
)
from wallet.schemas.fx import ConversionIn, ConversionOut, QuoteIn, QuoteOut
from wallet.services import fx

router = APIRouter(prefix="/v1")


@router.post(
    "/quotes",
    operation_id="create_quote",
    status_code=status.HTTP_201_CREATED,
    responses={
        201: {"links": conversion_link("$response.body#/id")},
        **bad_request(),
        **unauthorized(),
        422: problem_response(
            "`validation_error`, `same_currency` or `amount_too_small` (it would buy nothing)."
        ),
        **rate_limited("30 quotes per minute."),
    },
)
async def create_quote(
    body: QuoteIn, user_id: UserIdDep, session: SessionDep, settings: SettingsDep, clock: ClockDep
) -> QuoteOut:
    return await fx.create_quote(session, user_id, body, now=clock.now(), settings=settings)


@router.post(
    "/conversions",
    operation_id="create_conversion",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversionOut,
    responses=CONVERSION_RESPONSES,
)
async def create_conversion(
    request: Request, body: ConversionIn, user_id: UserIdDep, key: IdempotencyKeyDep
) -> JSONResponse:
    return await run_conversion(request, user_id=user_id, key=key, body=body)


async def run_conversion(
    request: Request, *, user_id: UUID, key: str, body: ConversionIn
) -> JSONResponse:
    """One conversion per key and per quote. The convert page runs exactly this too."""

    async def operation(session: AsyncSession, now: datetime) -> ConversionOut:
        return await fx.convert(session, user_id, body.quote_id, now=now)

    return await run_idempotent(
        request,
        user_id=user_id,
        key=key,
        payload=body,
        status_code=status.HTTP_201_CREATED,
        operation=operation,
    )
