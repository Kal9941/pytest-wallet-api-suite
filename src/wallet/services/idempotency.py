"""Idempotency keys: reserve in a short transaction, complete inside the money transaction.

A key is unique per user. A completed key replays its stored answer; a key still being
processed answers 409; a key past its lease (the server died mid-request) or past its TTL
is taken over by the next request.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import IdempotencyInProgress, IdempotencyKeyReused
from wallet.core.config import Settings
from wallet.db.models import IdempotencyKey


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
) -> UUID | Replay:
    fresh = {
        "fingerprint": fingerprint,
        "status": "processing",
        "response_status": None,
        "response_body": None,
        "locked_until": now + timedelta(seconds=settings.idempotency_lease_seconds),
        "expires_at": now + timedelta(hours=settings.idempotency_ttl_hours),
    }
    record_id = await session.scalar(
        insert(IdempotencyKey)
        .values(user_id=user_id, key=key, **fresh)
        .on_conflict_do_nothing(constraint="idempotency_keys_user_key")
        .returning(IdempotencyKey.id)
    )
    if record_id is not None:
        await session.commit()
        new_id: UUID = record_id
        return new_id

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
        await session.commit()
        return row.id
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


async def complete(
    session: AsyncSession, record_id: UUID, status: int, body: dict[str, Any]
) -> None:
    """Store the answer. No commit: it commits (or rolls back) with the caller's work."""
    await session.execute(
        update(IdempotencyKey)
        .where(IdempotencyKey.id == record_id)
        .values(status="completed", response_status=status, response_body=body)
    )


async def release(session: AsyncSession, record_id: UUID) -> None:
    """Forget a reservation whose request crashed, so the client may retry."""
    await session.execute(delete(IdempotencyKey).where(IdempotencyKey.id == record_id))
    await session.commit()
