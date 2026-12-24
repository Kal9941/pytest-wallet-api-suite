"""Fixed-window rate limits counted in PostgreSQL, so every API instance shares them.

A hit is one atomic upsert in its own committed statement: parallel attempts cannot exceed
the limit, and a refused request stays counted when its transaction rolls back. The window
starts at its first hit and is never extended: once full, the counter stops moving.
"""

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from ipaddress import IPv6Address, ip_address, ip_network
from uuid import UUID

from sqlalchemy import case, delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import RateLimited
from wallet.core.config import Settings
from wallet.core.keys import normalize_email
from wallet.db.models import RateLimit


@dataclass(frozen=True)
class Policy:
    limit: int
    window: timedelta


def login_policy(settings: Settings) -> Policy:
    return Policy(settings.login_rate_limit, timedelta(seconds=settings.login_rate_window_seconds))


def signup_policy(settings: Settings) -> Policy:
    return Policy(
        settings.signup_rate_limit, timedelta(seconds=settings.signup_rate_window_seconds)
    )


def lookup_policy(settings: Settings) -> Policy:
    return Policy(
        settings.lookup_rate_limit, timedelta(seconds=settings.lookup_rate_window_seconds)
    )


def quote_policy(settings: Settings) -> Policy:
    return Policy(settings.quote_rate_limit, timedelta(seconds=settings.quote_rate_window_seconds))


def login_bucket(email: str) -> str:
    return f"login:{normalize_email(email)}"


def signup_bucket(host: str | None) -> str:
    """One bucket per client address. An IPv6 client usually holds a whole /64, so that is one."""
    try:
        address = ip_address(host or "")
    except ValueError:
        return "signup:unknown"
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped is None:
            return f"signup:{ip_network((address, 64), strict=False)}"
        address = address.ipv4_mapped
    return f"signup:{address}"


def lookup_bucket(user_id: UUID) -> str:
    return f"lookup:{user_id}"


def quote_bucket(user_id: UUID) -> str:
    return f"quote:{user_id}"


def seconds_left(window_start: datetime, window: timedelta, now: datetime) -> int:
    return max(1, math.ceil((window_start + window - now).total_seconds()))


async def enforce(session: AsyncSession, bucket: str, policy: Policy, now: datetime) -> None:
    """Count one attempt and commit it; raise ``RateLimited`` when it is over the limit."""
    expired = RateLimit.window_start <= now - policy.window
    count, window_start = (
        await session.execute(
            insert(RateLimit)
            .values(bucket=bucket, window_start=now, count=1)
            .on_conflict_do_update(
                index_elements=[RateLimit.bucket],
                set_={
                    "window_start": case((expired, now), else_=RateLimit.window_start),
                    # Stops at limit + 1: enough to know that the bucket is full.
                    "count": case(
                        (expired, 1), else_=func.least(RateLimit.count + 1, policy.limit + 1)
                    ),
                },
            )
            .returning(RateLimit.count, RateLimit.window_start)
        )
    ).one()
    await session.commit()
    if count > policy.limit:
        raise RateLimited(seconds_left(window_start, policy.window, now))


async def clear(session: AsyncSession, bucket: str) -> None:
    """Forget the attempts. No commit: it commits with the caller's work."""
    await session.execute(delete(RateLimit).where(RateLimit.bucket == bucket))
