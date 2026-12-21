"""Auth routes."""

from fastapi import APIRouter, Response, status

from wallet.api.deps import SessionDep, SettingsDep, UserIdDep
from wallet.schemas.auth import LoginIn, RefreshIn, SignupIn, TokenPair, UserOut
from wallet.services import auth

router = APIRouter(prefix="/v1")


@router.post("/auth/signup", status_code=status.HTTP_201_CREATED)
async def signup(body: SignupIn, session: SessionDep) -> UserOut:
    return await auth.signup(session, body)


@router.post("/auth/login")
async def login(body: LoginIn, session: SessionDep, settings: SettingsDep) -> TokenPair:
    return await auth.login(session, body.email, body.password, settings)


@router.post("/auth/refresh")
async def refresh(body: RefreshIn, session: SessionDep, settings: SettingsDep) -> TokenPair:
    return await auth.refresh(session, body.refresh_token, settings)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: RefreshIn, session: SessionDep) -> Response:
    await auth.logout(session, body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me")
async def me(user_id: UserIdDep, session: SessionDep) -> UserOut:
    return await auth.profile(session, user_id)
