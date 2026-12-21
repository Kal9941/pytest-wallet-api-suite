"""Transfer route."""

from datetime import datetime

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.deps import SettingsDep, UserIdDep
from wallet.api.idempotency import TRANSFER_RESPONSES, IdempotencyKeyDep, run_idempotent
from wallet.schemas.transfers import TransferIn, TransferOut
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
