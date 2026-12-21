"""Transfer models."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictInt

from wallet.core.money import BIGINT_MAX, TRANSFER_MIN_CENTS
from wallet.schemas.wallet import KeyOwnerOut


class TransferIn(BaseModel):
    to_key: Annotated[str, Field(min_length=1, max_length=320)]
    amount_cents: Annotated[StrictInt, Field(ge=TRANSFER_MIN_CENTS, le=BIGINT_MAX)]
    description: Annotated[str | None, Field(max_length=140)] = None


class TransferOut(BaseModel):
    id: UUID
    amount_cents: int
    to: KeyOwnerOut
    balance_cents: int
    status: Literal["completed"]
    created_at: datetime
