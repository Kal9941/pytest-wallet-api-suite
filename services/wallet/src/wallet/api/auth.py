"""Auth routes."""

from fastapi import APIRouter, Response, status

from wallet.api.deps import ClientHostDep, ClockDep, SessionDep, SettingsDep, UserIdDep
from wallet.api.openapi import Responses, bad_request, problem_response, rate_limited, unauthorized
from wallet.schemas.auth import LoginIn, RefreshIn, SignupIn, TokenPair, UserOut
from wallet.services import auth

router = APIRouter(prefix="/v1")


def _refresh_token_responses() -> Responses:
    return {
        **bad_request(),
        401: problem_response(
            "`invalid_refresh_token`, or `token_reused` (the whole session was revoked)."
        ),
    }


@router.post(
    "/auth/signup",
    status_code=status.HTTP_201_CREATED,
    responses={
        **bad_request(),
        409: problem_response("`email_taken` or `alias_taken`."),
        **rate_limited("30 signups from this address in 1 hour."),
    },
)
async def signup(
    body: SignupIn,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    host: ClientHostDep,
) -> UserOut:
    return await auth.signup(session, body, host, settings, clock.now())


@router.post(
    "/auth/login",
    responses={
        **bad_request(),
        401: problem_response("`invalid_credentials`: same answer for an unknown email."),
        **rate_limited("5 failed attempts for this email in 15 minutes."),
    },
)
async def login(
    body: LoginIn, session: SessionDep, settings: SettingsDep, clock: ClockDep
) -> TokenPair:
    return await auth.login(session, body.email, body.password, settings, clock.now())


@router.post("/auth/refresh", responses=_refresh_token_responses())
async def refresh(body: RefreshIn, session: SessionDep, settings: SettingsDep) -> TokenPair:
    return await auth.refresh(session, body.refresh_token, settings)


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_refresh_token_responses(),
)
async def logout(body: RefreshIn, session: SessionDep) -> Response:
    await auth.logout(session, body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", responses=unauthorized())
async def me(user_id: UserIdDep, session: SessionDep) -> UserOut:
    return await auth.profile(session, user_id)
