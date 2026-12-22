"""Idempotency keys: reserve in a short transaction, complete inside the money transaction.

A key is unique per user. A completed key replays its stored answer; a key still being
processed answers 409; a key past its lease (the server died mid-request) or past its TTL
is taken over by the next request.

Every reservation or takeover gets a new ``lease_id`` (a fencing token). Completing or
releasing requires the current one, so a request that outlived its lease cannot store an
answer, and its money transaction is rolled back instead of committed.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import IdempotencyInProgress, IdempotencyKeyReused, Unauthorized
from wallet.core.config import Settings
from wallet.db.errors import FOREIGN_KEY_VIOLATION, sqlstate
from wallet.db.models import IdempotencyKey


@dataclass(frozen=True)
class Reservation:
    id: UUID
    lease_id: UUID


@dataclass(frozen=True)
class Replay:
    status: int
    body: dict[str, Any]


def fingerprint(method: str, path: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"{method} {path}\n{canonical}".encode()).hexdigest()


async def reserve(
    session: AsyncSession,
    *,
    user_id: UUID,
    key: str,
    fingerprint: str,
    now: datetime,
    settings: Settings,
) -> Reservation | Replay:
    lease_id = uuid4()
    fresh = {
        "lease_id": lease_id,
        "fingerprint": fingerprint,
        "status": "processing",
        "response_status": None,
        "response_body": None,
        "locked_until": now + timedelta(seconds=settings.idempotency_lease_seconds),
        "expires_at": now + timedelta(hours=settings.idempotency_ttl_hours),
    }
    try:
        record_id = await session.scalar(
            insert(IdempotencyKey)
            .values(user_id=user_id, key=key, **fresh)
            .on_conflict_do_nothing(constraint="idempotency_keys_user_key")
            .returning(IdempotencyKey.id)
        )
    except IntegrityError as exc:
        await session.rollback()
        if sqlstate(exc) == FOREIGN_KEY_VIOLATION:  # the token's user no longer exists
            raise Unauthorized from exc
        raise
    if record_id is not None:
        await session.commit()
        return Reservation(record_id, lease_id)

    row = await session.scalar(
        select(IdempotencyKey)
        .where(IdempotencyKey.user_id == user_id, IdempotencyKey.key == key)
        .with_for_update()
    )
    if row is None:  # deleted between the insert and the select: let the client retry
        await session.rollback()
        raise IdempotencyInProgress
    stale = row.status == "processing" and row.locked_until <= now
    if row.expires_at <= now or stale:
        await session.execute(
            update(IdempotencyKey).where(IdempotencyKey.id == row.id).values(**fresh)
        )
        record = Reservation(row.id, lease_id)
        await session.commit()
        return record
    # Read before the rollback: a rollback expires the loaded row.
    same_request = row.fingerprint == fingerprint
    status, body = row.response_status, row.response_body
    done = row.status == "completed" and status is not None and body is not None
    await session.rollback()
    if not same_request:
        raise IdempotencyKeyReused
    if not done or status is None or body is None:
        raise IdempotencyInProgress
    return Replay(status, body)


def _held(reservation: Reservation) -> Any:
    return (
        (IdempotencyKey.id == reservation.id)
        & (IdempotencyKey.lease_id == reservation.lease_id)
        & (IdempotencyKey.status == "processing")
    )


async def complete(
    session: AsyncSession, reservation: Reservation, status: int, body: dict[str, Any]
) -> bool:
    """Store the answer if this lease still holds the key. No commit: it commits (or rolls
    back) with the caller's work. ``False`` means another request took the key over."""
    result: CursorResult[Any] = await session.execute(  # type: ignore[assignment]
        update(IdempotencyKey)
        .where(_held(reservation))
        .values(status="completed", response_status=status, response_body=body)
    )
    return result.rowcount == 1


async def release(session: AsyncSession, reservation: Reservation) -> bool:
    """Forget a reservation whose request crashed, so the client may retry (lease holder only)."""
    result: CursorResult[Any] = await session.execute(  # type: ignore[assignment]
        delete(IdempotencyKey).where(_held(reservation))
    )
    await session.commit()
    return result.rowcount == 1
