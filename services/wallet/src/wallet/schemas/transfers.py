"""Transfer models."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from wallet.core.money import BIGINT_MAX, TRANSFER_MIN_CENTS, Currency
from wallet.schemas.body import Body
from wallet.schemas.text import NoNul
from wallet.schemas.wallet import KeyOwnerOut


class TransferIn(Body):
    to_key: Annotated[str, Field(min_length=1, max_length=320), NoNul]
    amount_cents: Annotated[StrictInt, Field(ge=TRANSFER_MIN_CENTS, le=BIGINT_MAX)]
    description: Annotated[str, Field(max_length=140), NoNul] | None = None
    currency: Currency = "BRL"


class TransferOut(BaseModel):
    id: UUID
    currency: Currency
    amount_cents: int
    to: KeyOwnerOut
    balance_cents: int
    status: Literal["completed"]
    created_at: datetime


class ReceiptOut(BaseModel):
    id: UUID
    currency: Currency
    amount_cents: int
    description: str | None
    status: Literal["completed"]
    created_at: datetime
    direction: Literal["sent", "received"]
    from_: KeyOwnerOut = Field(serialization_alias="from")
    to: KeyOwnerOut
