"""Transfer route."""

from fastapi import APIRouter, status

from wallet.api.deps import SessionDep, UserIdDep
from wallet.schemas.transfers import TransferIn, TransferOut
from wallet.services import transfers

router = APIRouter(prefix="/v1/transfers")


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_transfer(body: TransferIn, user_id: UserIdDep, session: SessionDep) -> TransferOut:
    return await transfers.transfer(session, user_id, body)
