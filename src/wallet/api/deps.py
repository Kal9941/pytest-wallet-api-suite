"""Shared request dependencies."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import Unauthorized
from wallet.core.clock import Clock
from wallet.core.config import Settings
from wallet.core.security import InvalidTokenError, decode_access_token
from wallet.db.session import get_session


def app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def app_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


async def current_user_id(
    settings: Annotated[Settings, Depends(app_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> UUID:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():  # RFC 7235: scheme is case-insensitive
        raise Unauthorized
    try:
        return decode_access_token(token.strip(), settings)
    except InvalidTokenError as exc:
        raise Unauthorized from exc


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(app_settings)]
UserIdDep = Annotated[UUID, Depends(current_user_id)]
ClockDep = Annotated[Clock, Depends(app_clock)]
