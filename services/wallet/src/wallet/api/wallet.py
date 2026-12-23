"""Wallet routes."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.deps import SessionDep, UserIdDep
from wallet.api.idempotency import IDEMPOTENT_RESPONSES, IdempotencyKeyDep, run_idempotent
from wallet.api.openapi import statement_link, unauthorized
from wallet.schemas.wallet import DepositIn, DepositOut, WalletOut
from wallet.services import wallet

router = APIRouter(prefix="/v1/wallet")


@router.get("", responses=unauthorized())
async def get_wallet(user_id: UserIdDep, session: SessionDep) -> WalletOut:
    w = await wallet.wallet_of(session, user_id)
    return WalletOut(balance_cents=w.balance_cents)


@router.post(
    "/deposits",
    status_code=status.HTTP_201_CREATED,
    response_model=DepositOut,
    responses={
        **IDEMPOTENT_RESPONSES,
        201: {**IDEMPOTENT_RESPONSES[201], "links": statement_link()},
    },
)
async def create_deposit(
    request: Request, body: DepositIn, user_id: UserIdDep, key: IdempotencyKeyDep
) -> JSONResponse:
    return await run_deposit(request, user_id=user_id, key=key, body=body)


async def run_deposit(
    request: Request, *, user_id: UUID, key: str, body: DepositIn
) -> JSONResponse:
    """One deposit per key. The deposit page runs exactly this too."""

    async def operation(session: AsyncSession, _: datetime) -> DepositOut:
        return await wallet.deposit(session, user_id, body.amount_cents)

    return await run_idempotent(
        request,
        user_id=user_id,
        key=key,
        payload=body,
        status_code=status.HTTP_201_CREATED,
        operation=operation,
    )
