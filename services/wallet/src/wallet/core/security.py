"""Password hashing (Argon2id), access tokens (JWT HS256) and refresh token helpers."""

import asyncio
import hashlib
import secrets
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from wallet.core.config import Settings

ALGORITHM = "HS256"
_hasher = PasswordHash((Argon2Hasher(),))
# Two threads: a burst of logins waits in line instead of taking every CPU and 64 MiB each.
_hash_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="argon2")


class InvalidTokenError(Exception):
    pass


def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return _hasher.verify(plain, hashed)


async def in_hash_pool[T](work: Callable[..., T], *args: object) -> T:
    """Run a password hash or check without stopping the event loop.

    The wait can be long: end the database transaction first, or it holds a connection.
    """
    return await asyncio.get_running_loop().run_in_executor(_hash_pool, work, *args)


def create_access_token(user_id: UUID, settings: Settings, now: datetime | None = None) -> str:
    issued = now or datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": issued,
        "exp": issued + timedelta(seconds=settings.access_token_ttl_seconds),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> UUID:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        return UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError) as exc:
        raise InvalidTokenError("invalid access token") from exc


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
