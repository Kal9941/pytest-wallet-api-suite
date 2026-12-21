"""Transfer routes."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.deps import SessionDep, SettingsDep, UserIdDep
from wallet.api.idempotency import TRANSFER_RESPONSES, IdempotencyKeyDep, run_idempotent
from wallet.api.openapi import problem_response, unauthorized
from wallet.schemas.transfers import ReceiptOut, TransferIn, TransferOut
from wallet.services import transfers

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
) -> JSONResponse:
    async def operation(session: AsyncSession, now: datetime) -> TransferOut:
        return await transfers.transfer(session, user_id, body, now=now, settings=settings)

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
