"""The browser session cookie, and the origin check that stops forged requests."""

from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, Request, Response
from fastapi.responses import RedirectResponse

from wallet.api.deps import SessionDep
from wallet.api.errors import AppError, Unauthorized
from wallet.core.config import Settings
from wallet.services import auth

SESSION_COOKIE = "wallet_session"


class ForbiddenOrigin(AppError):
    status, code, title = 403, "forbidden_origin", "Forbidden origin"
    detail = "This request did not come from this site."


async def check_origin(request: Request) -> None:
    """Refuse a POST that another site made the browser send. Host and port must both match."""
    if request.method != "POST":
        return
    origin = urlsplit(request.headers.get("origin", ""))
    if origin.scheme not in ("http", "https") or origin.netloc != request.headers.get("host"):
        raise ForbiddenOrigin


async def web_user(request: Request, session: SessionDep) -> UUID:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise Unauthorized
    return await auth.session_user(session, token)


WebUserDep = Annotated[UUID, Depends(web_user)]


def set_session(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.refresh_token_ttl_seconds,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_session(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


def redirect_to_login(request: Request) -> Response:
    """A page is redirected; an HTMX request tells the browser to go. Says why if a session died."""
    had_session = SESSION_COOKIE in request.cookies
    target = "/login?ended=1" if had_session else "/login"
    response: Response
    if "hx-request" in request.headers:
        response = Response(status_code=401, headers={"HX-Redirect": target})
    else:
        response = RedirectResponse(target, status_code=303)
    if had_session:
        clear_session(response, request.app.state.settings)
    return response
