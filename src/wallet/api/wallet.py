"""Wallet routes."""

from fastapi import APIRouter, status

from wallet.api.deps import SessionDep, UserIdDep
from wallet.schemas.wallet import DepositIn, DepositOut, WalletOut
from wallet.services import wallet

router = APIRouter(prefix="/v1/wallet")


@router.get("")
async def get_wallet(user_id: UserIdDep, session: SessionDep) -> WalletOut:
    w = await wallet.wallet_of(session, user_id)
    return WalletOut(balance_cents=w.balance_cents)


@router.post("/deposits", status_code=status.HTTP_201_CREATED)
async def create_deposit(body: DepositIn, user_id: UserIdDep, session: SessionDep) -> DepositOut:
    return await wallet.deposit(session, user_id, body.amount_cents)
