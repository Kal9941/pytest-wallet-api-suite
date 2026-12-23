"""Signup, login and the refresh-token lifecycle (rotation + reuse detection)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import (
    AliasTaken,
    EmailTaken,
    InvalidCredentials,
    InvalidRefreshToken,
    TokenReused,
    Unauthorized,
)
from wallet.core.config import Settings
from wallet.core.keys import normalize_email
from wallet.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    in_hash_pool,
    new_refresh_token,
    verify_password,
)
from wallet.repositories import tokens, users
from wallet.schemas.auth import KeyOut, SignupIn, TokenPair, UserOut
from wallet.services import rate_limit

# Verified when the email is unknown, so both login failures cost the same time.
_DUMMY_HASH = hash_password("not-a-real-password")


async def profile(session: AsyncSession, user_id: UUID) -> UserOut:
    user = await users.get_by_id(session, user_id)
    if user is None:
        raise Unauthorized
    keys = await users.list_keys(session, user_id)
    return UserOut(
        id=user.id,
        name=user.name,
        email=user.email,
        keys=[KeyOut.model_validate(k, from_attributes=True) for k in keys],
    )


async def signup(
    session: AsyncSession, data: SignupIn, host: str | None, settings: Settings, now: datetime
) -> UserOut:
    # A taken email is answered as such: the limit is what stops someone from trying a long list.
    bucket = rate_limit.signup_bucket(host)
    await rate_limit.enforce(session, bucket, rate_limit.signup_policy(settings), now)
    password_hash = await in_hash_pool(hash_password, data.password)
    try:
        user = await users.add_user(session, data.name, data.email, password_hash)
        await users.add_wallets(session, user.id)
        await users.add_key(session, user.id, "email", data.email)
    except IntegrityError as exc:
        raise EmailTaken from exc
    if data.alias is not None:
        try:
            await users.add_key(session, user.id, "alias", data.alias)
        except IntegrityError as exc:
            raise AliasTaken from exc
    await session.commit()
    return await profile(session, user.id)


async def _issue(
    session: AsyncSession,
    user_id: UUID,
    settings: Settings,
    family_id: UUID,
    parent_id: UUID | None = None,
) -> TokenPair:
    refresh = new_refresh_token()
    await tokens.add_token(
        session,
        user_id=user_id,
        family_id=family_id,
        token_hash=hash_refresh_token(refresh),
        expires_at=datetime.now(UTC) + timedelta(seconds=settings.refresh_token_ttl_seconds),
        parent_id=parent_id,
    )
    await session.commit()
    return TokenPair(
        access_token=create_access_token(user_id, settings),
        refresh_token=refresh,
        expires_in=settings.access_token_ttl_seconds,
    )


async def login(
    session: AsyncSession, email: str, password: str, settings: Settings, now: datetime
) -> TokenPair:
    # Counted before the password is checked: parallel guesses cannot slip past the limit.
    bucket = rate_limit.login_bucket(email)
    await rate_limit.enforce(session, bucket, rate_limit.login_policy(settings), now)
    user = await users.get_by_email(session, normalize_email(email))
    await session.commit()  # hold no connection while waiting for the check
    if user is None:
        await in_hash_pool(verify_password, password, _DUMMY_HASH)
        raise InvalidCredentials
    if not await in_hash_pool(verify_password, password, user.password_hash):
        raise InvalidCredentials
    await rate_limit.clear(session, bucket)  # commits together with the new session
    return await _issue(session, user.id, settings, family_id=uuid4())


async def session_user(session: AsyncSession, token: str) -> UUID:
    """The user of a browser session: a refresh token read as an opaque session id.

    Never rotated: two tabs rotating at once would look like token theft and close the session.
    """
    row = await tokens.get(session, hash_refresh_token(token))
    if row is None or row.revoked_at is not None or row.expires_at <= datetime.now(UTC):
        raise Unauthorized
    return row.user_id


async def refresh(session: AsyncSession, token: str, settings: Settings) -> TokenPair:
    now = datetime.now(UTC)
    row = await tokens.get_for_update(session, hash_refresh_token(token))
    if row is None or row.expires_at <= now:
        raise InvalidRefreshToken
    if row.revoked_at is not None:
        if await tokens.has_child(session, row.id):
            await tokens.revoke_family(session, row.family_id, now)
            await session.commit()
            raise TokenReused
        raise InvalidRefreshToken
    row.revoked_at = now
    return await _issue(session, row.user_id, settings, family_id=row.family_id, parent_id=row.id)


async def logout(session: AsyncSession, token: str) -> None:
    now = datetime.now(UTC)
    row = await tokens.get_for_update(session, hash_refresh_token(token))
    if row is None or row.expires_at <= now:
        raise InvalidRefreshToken
    if row.revoked_at is not None:
        # Same reuse detection as /refresh: a rotated token showing up again means theft.
        if await tokens.has_child(session, row.id):
            await tokens.revoke_family(session, row.family_id, now)
            await session.commit()
            raise TokenReused
        raise InvalidRefreshToken
    row.revoked_at = now
    await session.commit()
