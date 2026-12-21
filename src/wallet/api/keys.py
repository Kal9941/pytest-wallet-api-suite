"""Key lookup route: confirms a transfer target without leaking ids or balances."""

from typing import Annotated

from fastapi import APIRouter, Path

from wallet.api.deps import SessionDep, UserIdDep
from wallet.api.openapi import problem_response, unauthorized
from wallet.schemas.wallet import KeyOwnerOut
from wallet.services import wallet

router = APIRouter(prefix="/v1/keys")


@router.get(
    "/{key}",
    responses={
        **unauthorized(),
        404: problem_response("`key_not_found`: no account uses this key."),
    },
)
async def lookup(
    key: Annotated[str, Path(max_length=320, pattern=r"^[^\x00]+$")],
    _: UserIdDep,
    session: SessionDep,
) -> KeyOwnerOut:
    return await wallet.lookup_key(session, key)
