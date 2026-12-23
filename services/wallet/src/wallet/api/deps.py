"""Shared request dependencies."""

from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.errors import Unauthorized
from wallet.clients.antifraud import Antifraud
from wallet.core.clock import Clock
from wallet.core.config import Settings
from wallet.core.security import InvalidTokenError, decode_access_token
from wallet.db.session import get_session

# auto_error=False: a missing or non-Bearer header is answered by our own problem details.
_bearer = HTTPBearer(auto_error=False, description="Access token from /v1/auth/login.")


def app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def app_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


def app_antifraud(request: Request) -> Antifraud:
    antifraud: Antifraud = request.app.state.antifraud
    return antifraud


def client_host(request: Request) -> str | None:
    """The peer's address. Behind a proxy, uvicorn's FORWARDED_ALLOW_IPS makes it the client's."""
    return request.client.host if request.client else None


async def current_user_id(
    settings: Annotated[Settings, Depends(app_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(_bearer)],
) -> UUID:
    token = credentials.credentials.strip() if credentials else ""
    if not token:
        raise Unauthorized
    try:
        return decode_access_token(token, settings)
    except InvalidTokenError as exc:
        raise Unauthorized from exc


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(app_settings)]
UserIdDep = Annotated[UUID, Depends(current_user_id)]
ClientHostDep = Annotated[str | None, Depends(client_host)]
ClockDep = Annotated[Clock, Depends(app_clock)]
AntifraudDep = Annotated[Antifraud, Depends(app_antifraud)]
