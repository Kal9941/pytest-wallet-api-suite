"""Statement models."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from wallet.core.money import Currency
from wallet.schemas.wallet import KeyOwnerOut


class ConversionSides(BaseModel):
    from_currency: Currency
    from_cents: int
    to_currency: Currency
    to_cents: int
    rate: str  # the price of one unit of to_currency, as in its quote


class EntryOut(BaseModel):
    id: UUID
    type: str
    currency: Currency
    amount_cents: int
    created_at: datetime
    description: str | None
    transfer_id: UUID | None  # opens the receipt; null on deposits
    counterparty: KeyOwnerOut | None
    conversion: ConversionSides | None


class StatementOut(BaseModel):
    items: list[EntryOut]
    next_cursor: str | None
