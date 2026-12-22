"""Home page: balance, activity, deposit and keys."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.deps import ClockDep, SessionDep
from wallet.core.clock import Clock
from wallet.services import auth
from wallet.services.statement import statement_page
from wallet.services.wallet import wallet_of
from wallet.web.routing import HtmlRoute
from wallet.web.security import WebUserDep, check_origin
from wallet.web.templating import render

PAGE_SIZE = 10

router = APIRouter(
    route_class=HtmlRoute, include_in_schema=False, dependencies=[Depends(check_origin)]
)


async def _money_context(session: AsyncSession, user_id: UUID, clock: Clock) -> dict[str, Any]:
    """The balance and the newest entries: what every money operation changes on this page."""
    return {
        "balance_cents": (await wallet_of(session, user_id)).balance_cents,
        "statement": await statement_page(session, user_id, limit=PAGE_SIZE, cursor=None),
        "now": clock.now(),
    }


@router.get("/")
async def home(
    request: Request, user_id: WebUserDep, session: SessionDep, clock: ClockDep
) -> Response:
    context = await _money_context(session, user_id, clock)
    return render(request, "home.html", {"user": await auth.profile(session, user_id), **context})
