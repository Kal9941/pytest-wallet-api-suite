"""Opaque statement cursor: URL-safe base64 of "<created_at ISO>|<id>"."""

import base64
import binascii
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID


class InvalidCursorError(ValueError):
    pass


@dataclass(frozen=True)
class Cursor:
    created_at: datetime
    id: UUID


def encode_cursor(c: Cursor) -> str:
    return base64.urlsafe_b64encode(f"{c.created_at.isoformat()}|{c.id}".encode()).decode()


def decode_cursor(raw: str) -> Cursor:
    try:
        text = base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8")
        stamp, _, ident = text.partition("|")
        created_at = datetime.fromisoformat(stamp)
        cursor_id = UUID(ident)
        if created_at.tzinfo is None:
            raise ValueError("naive timestamp")
        created_at.astimezone(UTC)  # the database compares in UTC: reject what cannot convert
    except (binascii.Error, UnicodeError, ValueError, OverflowError) as exc:
        raise InvalidCursorError("invalid cursor") from exc
    return Cursor(created_at, cursor_id)
