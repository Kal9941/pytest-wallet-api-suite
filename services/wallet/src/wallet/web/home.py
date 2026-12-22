"""Home page: balance, activity, deposit and keys."""

import logging
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Request, Response
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from wallet.api.deps import ClockDep, SessionDep
from wallet.api.errors import InvalidCursor
from wallet.api.wallet import run_deposit
from wallet.core.clock import Clock
from wallet.schemas.wallet import DepositIn
from wallet.services import auth
from wallet.services.statement import statement_page
from wallet.services.wallet import wallet_of
from wallet.web.money import AmountFormatError, format_brl, parse_brl
from wallet.web.outcomes import ANSWER, is_key, new_key, settle
from wallet.web.routing import HtmlRoute
from wallet.web.security import WebUserDep, check_origin
from wallet.web.templating import render

logger = logging.getLogger("wallet")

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
    context = {
        "user": await auth.profile(session, user_id),
        "key": new_key(),
        **await _money_context(session, user_id, clock),
    }
    return render(request, "home.html", context)


@router.get("/statement")
async def older(
    request: Request, user_id: WebUserDep, session: SessionDep, clock: ClockDep, cursor: str = ""
) -> Response:
    try:
        page = await statement_page(session, user_id, limit=PAGE_SIZE, cursor=cursor)
    except InvalidCursor as exc:
        return render(request, "_fragments/statement_error.html", status=exc.status)
    context = {"statement": page, "now": clock.now()}
    return render(request, "_fragments/statement_rows.html", context)


# Outcomes that leave a doubt: the same key asks again, so nothing can be deposited twice.
_PENDING = {
    "idempotency_in_progress": (
        {"title": "Still processing", "text": "Check again in a moment."},
        "Check again",
    ),
    "concurrent_update": (
        {"title": "Not deposited yet", "text": "Another operation was running."},
        "Try again",
    ),
}
_UNKNOWN = (
    {
        "title": "We could not confirm this deposit",
        "text": "Check again: it will not be made twice.",
    },
    "Check again",
)


@router.post("/deposits")
async def deposit(
    request: Request,
    user_id: WebUserDep,
    session: SessionDep,
    clock: ClockDep,
    amount: Annotated[str, Form()] = "",
    idempotency_key: Annotated[str, Form()] = "",
) -> Response:
    form: dict[str, Any] = {"amount": amount, "key": idempotency_key}

    def answer(status: int, **context: Any) -> Response:
        response = render(request, "_fragments/deposit.html", form | context, status=status)
        response.headers[ANSWER] = "1"
        return response

    async def answer_with_money(status: int, **context: Any) -> Response:
        """The money already moved: failing to refresh the page must not hide that."""
        try:
            money = await _money_context(session, user_id, clock)
            return answer(status, oob=True, **context, **money)
        except Exception:
            logger.exception("deposit answered, but the home page could not be refreshed")
            return answer(status, stale=True, **context)

    if not is_key(idempotency_key):
        return answer(422, key=new_key(), error="This form expired. Try again.")
    try:
        body = DepositIn(amount_cents=parse_brl(amount))
    except AmountFormatError:
        return answer(422, error="Use the format 1.234,56.")
    except ValidationError:
        return answer(422, error="Enter an amount from R$ 1,00 to R$ 10.000,00.")

    await session.commit()  # the run opens its own sessions: do not hold a second connection
    outcome = await settle(run_deposit(request, user_id=user_id, key=idempotency_key, body=body))
    if outcome.code is None:
        done = f"{format_brl(body.amount_cents)} added to your balance."
        return await answer_with_money(200, amount="", key=new_key(), done=done)
    if outcome.code == "idempotency_key_reused":
        used = {
            "title": "Check your activity first",
            "text": "This form already made a deposit with another amount.",
        }
        return await answer_with_money(outcome.status, key=new_key(), alert=used)
    alert, action = _PENDING.get(outcome.code, _UNKNOWN)
    return answer(outcome.status, alert=alert, action=action)
