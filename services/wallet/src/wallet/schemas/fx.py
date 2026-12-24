"""Quote and conversion models."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from wallet.core.money import CONVERT_MAX_CENTS, CONVERT_MIN_CENTS, Currency
from wallet.schemas.body import Body
from wallet.schemas.wallet import BalanceOut


class QuoteIn(Body):
    from_currency: Currency
    to_currency: Currency
    amount_cents: Annotated[StrictInt, Field(ge=CONVERT_MIN_CENTS, le=CONVERT_MAX_CENTS)]


class QuoteOut(BaseModel):
    id: UUID
    from_currency: Currency
    to_currency: Currency
    from_cents: int
    to_cents: int
    rate: str  # the price of one unit of to_currency, for people: to_cents is what counts
    expires_at: datetime


class ConversionIn(Body):
    quote_id: UUID


class ConversionOut(BaseModel):
    id: UUID
    from_currency: Currency
    to_currency: Currency
    from_cents: int
    to_cents: int
    balances: list[BalanceOut]  # the two wallets it touched
    created_at: datetime
