"""Wallet, deposit and key lookup models."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from wallet.core.money import DEPOSIT_MAX_CENTS, DEPOSIT_MIN_CENTS


class WalletOut(BaseModel):
    balance_cents: int


class DepositIn(BaseModel):
    amount_cents: Annotated[StrictInt, Field(ge=DEPOSIT_MIN_CENTS, le=DEPOSIT_MAX_CENTS)]


class DepositOut(BaseModel):
    entry_id: UUID
    balance_cents: int


class KeyOwnerOut(BaseModel):
    name: str
    masked_email: str
