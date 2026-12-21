"""Statement models."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from wallet.schemas.wallet import KeyOwnerOut


class EntryOut(BaseModel):
    id: UUID
    type: str
    amount_cents: int
    created_at: datetime
    description: str | None
    counterparty: KeyOwnerOut | None


class StatementOut(BaseModel):
    items: list[EntryOut]
    next_cursor: str | None
