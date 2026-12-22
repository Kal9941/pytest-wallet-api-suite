"""Transfer routes."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.deps import AntifraudDep, ClockDep, SessionDep, SettingsDep, UserIdDep
from wallet.api.idempotency import TRANSFER_RESPONSES, IdempotencyKeyDep, run_idempotent
from wallet.api.openapi import problem_response, unauthorized
from wallet.clients.antifraud import Antifraud
from wallet.core.clock import Clock
from wallet.core.config import Settings
from wallet.schemas.transfers import ReceiptOut, TransferIn, TransferOut
from wallet.services import rate_limit, transfers

router = APIRouter(prefix="/v1/transfers")


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=TransferOut,
    responses=TRANSFER_RESPONSES,
)
async def create_transfer(
    request: Request,
    body: TransferIn,
    user_id: UserIdDep,
    key: IdempotencyKeyDep,
    settings: SettingsDep,
    clock: ClockDep,
    antifraud: AntifraudDep,
) -> JSONResponse:
    return await run_transfer(
        request,
        user_id=user_id,
        key=key,
        body=body,
        settings=settings,
        antifraud=antifraud,
        clock=clock,
    )


async def run_transfer(
    request: Request,
    *,
    user_id: UUID,
    key: str,
    body: TransferIn,
    settings: Settings,
    clock: Clock,
    antifraud: Antifraud,
) -> JSONResponse:
    """One transfer per key, lookup limit included. The transfer page runs exactly this too."""
    # Resolving to_key reveals who has an account, so it costs a key lookup. Counted before
    # the idempotency reservation (a 429 is never stored), in a session closed before it.
    async with request.app.state.sessionmaker() as s:
        await rate_limit.enforce(
            s,
            rate_limit.lookup_bucket(user_id),
            rate_limit.lookup_policy(settings),
            clock.now(),
        )

    async def operation(session: AsyncSession, now: datetime) -> TransferOut:
        return await transfers.transfer(
            session, user_id, body, now=now, settings=settings, antifraud=antifraud
        )

    return await run_idempotent(
        request,
        user_id=user_id,
        key=key,
        payload=body,
        status_code=status.HTTP_201_CREATED,
        operation=operation,
    )


@router.get(
    "/{transfer_id}",
    operation_id="get_transfer",
    responses={
        **unauthorized(),
        404: problem_response(
            "`transfer_not_found`: it does not exist, or you are not one of its parties."
        ),
    },
)
async def get_transfer(transfer_id: UUID, user_id: UserIdDep, session: SessionDep) -> ReceiptOut:
    return await transfers.receipt(session, user_id, transfer_id)
