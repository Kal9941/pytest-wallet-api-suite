"""Wallet, deposit and key lookup models."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from wallet.core.money import DEPOSIT_MAX_CENTS, DEPOSIT_MIN_CENTS, Currency
from wallet.schemas.body import Body


class BalanceOut(BaseModel):
    currency: Currency
    balance_cents: int


class WalletOut(BaseModel):
    balance_cents: int  # in reais, as before there were other currencies
    balances: list[BalanceOut]


class DepositIn(Body):
    amount_cents: Annotated[StrictInt, Field(ge=DEPOSIT_MIN_CENTS, le=DEPOSIT_MAX_CENTS)]
    currency: Currency = "BRL"


class DepositOut(BaseModel):
    entry_id: UUID
    currency: Currency
    balance_cents: int


class KeyOwnerOut(BaseModel):
    name: str
    masked_email: str
