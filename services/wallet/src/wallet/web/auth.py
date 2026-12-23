"""Signup, login and logout pages."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from wallet.api.deps import ClientHostDep, ClockDep, SessionDep, SettingsDep
from wallet.api.errors import (
    AliasTaken,
    AppError,
    EmailTaken,
    InvalidCredentials,
    InvalidRefreshToken,
    RateLimited,
    TokenReused,
    Unauthorized,
)
from wallet.schemas.auth import LoginIn, SignupIn
from wallet.services import auth
from wallet.web.outcomes import message, retry_text
from wallet.web.routing import HtmlRoute
from wallet.web.security import SESSION_COOKIE, check_origin, clear_session, set_session, web_user
from wallet.web.templating import render

router = APIRouter(
    route_class=HtmlRoute, include_in_schema=False, dependencies=[Depends(check_origin)]
)

SIGNUP_ERRORS = {
    "name": "Enter a name of up to 80 characters.",
    "email": "Enter a valid email.",
    "password": "Use 8 to 128 characters.",
    "alias": "Use 3 to 30 characters: a to z, 0 to 9, dot or underscore.",
    "email_taken": "An account with this email already exists.",
    "alias_taken": "This alias is already in use.",
}


async def _signed_in(request: Request, session: SessionDep) -> bool:
    try:
        await web_user(request, session)
    except Unauthorized:
        return False
    return True


def _too_many(
    request: Request, template: str, context: dict[str, Any], exc: RateLimited
) -> Response:
    wait = exc.headers["Retry-After"]
    notice = {"title": "Too many attempts", "text": retry_text(int(wait))}
    response = render(request, template, context | {"notice": notice}, status=429)
    response.headers["Retry-After"] = wait
    return response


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
        return _too_many(request, "login.html", {"email": email}, exc)
    signed_in = RedirectResponse("/", status_code=303)
    set_session(signed_in, pair.refresh_token, settings)
    return signed_in


@router.get("/signup")
async def signup_page(request: Request, signed_in: SignedInDep) -> Response:
    if signed_in:
        return RedirectResponse("/", status_code=303)
    return render(request, "signup.html", {"form": {}, "errors": {}})


@router.post("/signup")
async def signup(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    host: ClientHostDep,
    name: Annotated[str, Form()] = "",
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    alias: Annotated[str, Form()] = "",
) -> Response:
    form = {"name": name, "email": email, "alias": alias}

    def refused(status: int, *codes: str) -> Response:
        errors = {code: SIGNUP_ERRORS[code] for code in codes}
        return render(request, "signup.html", {"form": form, "errors": errors}, status=status)

    try:
        data = SignupIn(name=name, email=email, password=password, alias=alias.strip() or None)
        await auth.signup(session, data, host, settings, clock.now())
    except ValidationError as exc:
        return refused(422, *(str(error["loc"][0]) for error in exc.errors()))
    except (EmailTaken, AliasTaken) as exc:
        return refused(exc.status, exc.code)
    except RateLimited as exc:
        return _too_many(request, "signup.html", {"form": form, "errors": {}}, exc)
    try:
        pair = await auth.login(session, data.email, password, settings, clock.now())
    except AppError:  # the account exists; only the shortcut into it failed
        return RedirectResponse("/login", status_code=303)
    response = RedirectResponse("/", status_code=303)
    set_session(response, pair.refresh_token, settings)
    return response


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
