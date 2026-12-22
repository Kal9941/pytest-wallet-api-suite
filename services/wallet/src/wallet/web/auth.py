"""Login and logout pages."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from wallet.api.deps import ClockDep, SessionDep, SettingsDep
from wallet.api.errors import (
    InvalidCredentials,
    InvalidRefreshToken,
    RateLimited,
    TokenReused,
    Unauthorized,
)
from wallet.schemas.auth import LoginIn
from wallet.services import auth
from wallet.web.outcomes import message, retry_text
from wallet.web.routing import HtmlRoute
from wallet.web.security import SESSION_COOKIE, check_origin, clear_session, set_session, web_user
from wallet.web.templating import render

router = APIRouter(
    route_class=HtmlRoute, include_in_schema=False, dependencies=[Depends(check_origin)]
)


async def _signed_in(request: Request, session: SessionDep) -> bool:
    try:
        await web_user(request, session)
    except Unauthorized:
        return False
    return True


SignedInDep = Annotated[bool, Depends(_signed_in)]


@router.get("/login")
async def login_page(request: Request, signed_in: SignedInDep, ended: bool = False) -> Response:
    if signed_in:
        return RedirectResponse("/", status_code=303)
    notice = None
    if ended:
        notice = {"title": "Your session ended", "text": "Log in again to continue."}
    return render(request, "login.html", {"notice": notice})


@router.post("/login")
async def login(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    try:
        # An address no account can have is an ordinary wrong login, not a different answer.
        data = LoginIn(email=email, password=password)
        pair = await auth.login(session, data.email, data.password, settings, clock.now())
    except (InvalidCredentials, ValidationError):
        error = {"title": "Could not log in", "text": message(InvalidCredentials.code)}
        return render(request, "login.html", {"error": error, "email": email}, status=401)
    except RateLimited as exc:
        wait = exc.headers["Retry-After"]
        notice = {"title": "Too many attempts", "text": retry_text(int(wait))}
        response = render(request, "login.html", {"notice": notice, "email": email}, status=429)
        response.headers["Retry-After"] = wait
        return response
    signed_in = RedirectResponse("/", status_code=303)
    set_session(signed_in, pair.refresh_token, settings)
    return signed_in


@router.post("/logout")
async def logout(request: Request, session: SessionDep, settings: SettingsDep) -> Response:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        try:
            await auth.logout(session, token)
        except (InvalidRefreshToken, TokenReused):
            pass  # already closed: the user asked to be out, and is
    response = RedirectResponse("/login", status_code=303)
    clear_session(response, settings)
    return response
