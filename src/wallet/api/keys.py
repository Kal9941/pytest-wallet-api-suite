"""Key lookup route: confirms a transfer target without leaking ids or balances."""

from typing import Annotated

from fastapi import APIRouter, Path

from wallet.api.deps import ClockDep, SessionDep, SettingsDep, UserIdDep
from wallet.api.openapi import problem_response, rate_limited, unauthorized
from wallet.schemas.wallet import KeyOwnerOut
from wallet.services import rate_limit, wallet

router = APIRouter(prefix="/v1/keys")


@router.get(
    "/{key}",
    responses={
        **unauthorized(),
        404: problem_response("`key_not_found`: no account uses this key."),
        **rate_limited("30 key lookups per minute, transfers included."),
    },
)
async def lookup(
    key: Annotated[str, Path(max_length=320, pattern=r"^[^\x00]+$")],
    user_id: UserIdDep,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> KeyOwnerOut:
    await wallet.wallet_of(session, user_id)  # a deleted user's token must not resolve keys
    await rate_limit.enforce(
        session,
        rate_limit.lookup_bucket(user_id),
        rate_limit.lookup_policy(settings),
        clock.now(),
    )
    return await wallet.lookup_key(session, key)
