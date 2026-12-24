"""Transfer in two steps (form, then review and send) and the receipt.

The review creates the idempotency key. Sending again after a doubt reuses it, so nothing is
paid twice; a refusal goes back to the form without it, because a refusal is stored in the key.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Request, Response
from pydantic import ValidationError

from wallet.api.deps import AntifraudDep, ClockDep, SessionDep, SettingsDep
from wallet.api.errors import KeyNotFound, RateLimited, TransferNotFound
from wallet.api.transfers import run_transfer
from wallet.schemas.transfers import TransferIn
from wallet.services import rate_limit, transfers, wallet
from wallet.web.money import AmountFormatError, format_money, parse_amount, pick_currency
from wallet.web.outcomes import ANSWER, Outcome, is_key, new_key, retry_text, settle
from wallet.web.routing import HtmlRoute, error_page
from wallet.web.security import WebUserDep, check_origin
from wallet.web.templating import render

router = APIRouter(
    route_class=HtmlRoute, include_in_schema=False, dependencies=[Depends(check_origin)]
)

UNKNOWN_KEY = "No account uses this key."
# Refusals that point at a field of the form.
FIELD_REFUSALS = {
    "key_not_found": ("to_key", UNKNOWN_KEY),
    "self_transfer": ("to_key", "This key is yours. Choose who receives."),
    "insufficient_funds": ("amount", "Your balance does not cover this transfer."),
    "daily_limit_exceeded": ("amount", "This would pass your transfer limit for today."),
}
FORM_ALERTS = {
    "transfer_denied": {
        "title": "Transfer refused",
        "text": "The security checks refused this transfer. No money left your account.",
    },
    "idempotency_key_reused": {
        "title": "Check your activity first",
        "text": "This review was already used for another transfer.",
    },
}


class InvalidForm(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        self.errors = errors


class TransferForm:
    """What the user typed. Kept as typed, so that every answer can show it again."""

    def __init__(
        self,
        to_key: Annotated[str, Form()] = "",
        amount: Annotated[str, Form()] = "",
        description: Annotated[str, Form()] = "",
        currency: Annotated[str, Form()] = "BRL",
    ) -> None:
        self.to_key, self.amount, self.description = to_key, amount, description
        self.currency = currency

    def parse(self) -> TransferIn:
        errors: dict[str, str] = {}
        cents = 1
        try:
            cents = parse_amount(self.amount)
        except AmountFormatError:
            errors["amount"] = "Use the format 1.234,56."
        try:
            body = TransferIn.model_validate(
                {
                    "to_key": self.to_key.strip(),
                    "amount_cents": cents,
                    "description": self.description.strip() or None,
                    "currency": self.currency,
                }
            )
        except ValidationError as exc:
            for error in exc.errors():
                match error["loc"][0], error["type"]:
                    case "amount_cents", "greater_than_equal":
                        least = format_money(1, pick_currency(self.currency))
                        errors["amount"] = f"Enter an amount of at least {least}."
                    case "amount_cents", _:
                        errors["amount"] = "This amount is too large."
                    case "to_key", _:
                        errors["to_key"] = "Enter an email or alias."
                    case "currency", _:
                        errors["currency"] = "Choose a currency."
                    case _:
                        errors["description"] = "Use up to 140 characters."
            raise InvalidForm(errors) from exc
        if errors:
            raise InvalidForm(errors)
        return body


FormDep = Annotated[TransferForm, Depends()]


async def _back_to_form(
    request: Request,
    session: SessionDep,
    user_id: UUID,
    form: TransferForm,
    status: int,
    *,
    errors: dict[str, str] | None = None,
    alert: dict[str, str] | None = None,
) -> Response:
    context = {
        "form": form,
        "currency": pick_currency(form.currency),
        "errors": errors or {},
        "alert": alert,
        "balances": (await wallet.balances(session, user_id)).balances,
        "clear_review": True,
    }
    response = render(request, "_fragments/transfer_form.html", context, status=status)
    response.headers.update({"HX-Retarget": "#transfer", "HX-Reswap": "outerHTML", ANSWER: "1"})
    return response


@router.get("/transfer")
async def transfer_page(
    request: Request, user_id: WebUserDep, session: SessionDep, currency: str = ""
) -> Response:
    context: dict[str, Any] = {
        "form": {},
        "currency": pick_currency(currency),
        "errors": {},
        "balances": (await wallet.balances(session, user_id)).balances,
    }
    return render(request, "transfer.html", context)


@router.post("/transfer/review")
async def review(
    request: Request,
    form: FormDep,
    user_id: WebUserDep,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> Response:
    try:
        body = form.parse()
        await rate_limit.enforce(
            session,
            rate_limit.lookup_bucket(user_id),
            rate_limit.lookup_policy(settings),
            clock.now(),
        )
        receiver = await wallet.lookup_key(session, body.to_key)
    except InvalidForm as exc:
        return await _back_to_form(request, session, user_id, form, 422, errors=exc.errors)
    except KeyNotFound as exc:
        errors = {"to_key": UNKNOWN_KEY}
        return await _back_to_form(request, session, user_id, form, exc.status, errors=errors)
    except RateLimited as exc:
        wait = exc.headers["Retry-After"]
        alert = {"title": "Too many attempts", "text": retry_text(int(wait))}
        response = await _back_to_form(request, session, user_id, form, exc.status, alert=alert)
        response.headers["Retry-After"] = wait
        return response
    context = {
        "form": form,
        "amount_cents": body.amount_cents,
        "currency": body.currency,
        "receiver": receiver,
        "key": new_key(),
    }
    response = render(request, "_fragments/review.html", context)
    response.headers[ANSWER] = "1"
    return response


def _doubt(outcome: Outcome, *, before: bool) -> dict[str, Any]:
    """The dialog for an outcome that keeps the key. ``uncertain``: money may have moved.

    ``before``: an earlier send of this key is still unexplained. The other "not sent" answers
    come from running the key, so they settle that; a 429 comes before the key is read.
    """
    safe = "No money left your account."
    match outcome.code:
        case "rate_limited" if before:
            title = "We could not confirm this transfer"
            text = f"{retry_text(outcome.retry_after or 60)} It will not be paid twice."
        case "antifraud_unavailable":
            title, text = "Not sent yet", f"The security checks are unavailable. {safe}"
        case "concurrent_update":
            title, text = "Not sent yet", f"Another operation was running. {safe}"
        case "rate_limited":
            title, text = "Not sent yet", f"{safe} {retry_text(outcome.retry_after or 60)}"
        case "idempotency_in_progress":
            title, text = "Still processing", "Check again in a moment. It will not be paid twice."
        case _:
            title = "We could not confirm this transfer"
            text = "Check again: it will not be paid twice."
    uncertain = title != "Not sent yet"
    return {
        "alert": {"title": title, "text": text},
        "uncertain": uncertain,
        "action": "Check again" if uncertain else "Try again",
    }


@router.post("/transfer")
async def send(
    request: Request,
    form: FormDep,
    user_id: WebUserDep,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    antifraud: AntifraudDep,
    idempotency_key: Annotated[str, Form()] = "",
    doubt: Annotated[str, Form()] = "",
) -> Response:
    try:
        body = form.parse()
    except InvalidForm as exc:
        return await _back_to_form(request, session, user_id, form, 422, errors=exc.errors)
    if not is_key(idempotency_key):
        expired = {"title": "This review expired", "text": "Review the transfer again."}
        return await _back_to_form(request, session, user_id, form, 422, alert=expired)

    await session.commit()  # the run opens its own sessions: do not hold a second connection
    outcome = await settle(
        run_transfer(
            request,
            user_id=user_id,
            key=idempotency_key,
            body=body,
            settings=settings,
            clock=clock,
            antifraud=antifraud,
        )
    )
    if outcome.code is None:
        return Response(headers={"HX-Redirect": f"/receipts/{outcome.body['id']}", ANSWER: "1"})
    if outcome.code in FIELD_REFUSALS:
        name, text = FIELD_REFUSALS[outcome.code]
        return await _back_to_form(
            request, session, user_id, form, outcome.status, errors={name: text}
        )
    if outcome.code in FORM_ALERTS:
        alert = FORM_ALERTS[outcome.code]
        return await _back_to_form(request, session, user_id, form, outcome.status, alert=alert)
    context = {
        "form": form,
        "amount_cents": body.amount_cents,
        "currency": body.currency,
        "key": idempotency_key,
        **_doubt(outcome, before=bool(doubt)),
    }
    response = render(request, "_fragments/review.html", context, status=outcome.status)
    response.headers[ANSWER] = "1"
    if outcome.retry_after is not None:
        response.headers["Retry-After"] = str(outcome.retry_after)
    return response


@router.get("/receipts/{transfer_id}")
async def receipt(
    request: Request, transfer_id: str, user_id: WebUserDep, session: SessionDep
) -> Response:
    try:
        found = await transfers.receipt(session, user_id, UUID(transfer_id))
    except (ValueError, TransferNotFound):
        # The same page for a missing receipt, someone else's and a malformed id.
        return error_page(request, 404, "transfer_not_found", title="Receipt not found")
    return render(request, "receipt.html", {"receipt": found})
