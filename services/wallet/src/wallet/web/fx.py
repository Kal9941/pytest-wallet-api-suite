"""Convert in two steps (form, then the price and confirm).

The review asks for a quote and creates the idempotency key. Confirming sends both: the quote
fixes the price, the key makes a repeated send safe. An expired price is replaced by a new one,
which the person has to accept again: nothing is ever converted at a price that was not shown.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Request, Response
from pydantic import ValidationError

from wallet.api.deps import ClockDep, SessionDep, SettingsDep
from wallet.api.errors import AmountTooSmall, QuoteNotFound, RateLimited, SameCurrency
from wallet.api.fx import run_conversion
from wallet.core.money import Currency
from wallet.schemas.fx import ConversionIn, QuoteIn, QuoteOut
from wallet.services import fx, wallet
from wallet.web.money import (
    AmountFormatError,
    format_amount,
    format_money,
    parse_amount,
    pick_currency,
)
from wallet.web.outcomes import ANSWER, Outcome, is_key, new_key, retry_text, settle
from wallet.web.routing import HtmlRoute
from wallet.web.security import WebUserDep, check_origin
from wallet.web.templating import home_path, render

router = APIRouter(
    route_class=HtmlRoute, include_in_schema=False, dependencies=[Depends(check_origin)]
)

EXPIRED = {"title": "This price expired", "text": "Nothing was converted. Ask for the price again."}
NEW_PRICE = {
    "title": "That price expired",
    "text": "Nothing was converted. This is the price now.",
}
USED = {
    "title": "Check your activity first",
    "text": "This price was already used for a conversion.",
}


def other_than(currency: Currency) -> Currency:
    return "USD" if currency == "BRL" else "BRL"


def _parse(source: str, target: str, amount: str) -> tuple[QuoteIn | None, dict[str, str]]:
    errors: dict[str, str] = {}
    cents = 1
    try:
        cents = parse_amount(amount)
    except AmountFormatError:
        errors["amount"] = "Use the format 1.234,56."
    try:
        data = QuoteIn.model_validate(
            {"from_currency": source, "to_currency": target, "amount_cents": cents}
        )
    except ValidationError as exc:
        for error in exc.errors():
            match error["loc"][0], error["type"]:
                case "amount_cents", "greater_than_equal":
                    least = format_money(1, pick_currency(source))
                    errors["amount"] = f"Enter an amount of at least {least}."
                case "amount_cents", _:
                    errors["amount"] = "This amount is too large."
                case name, _:
                    errors[str(name)] = "Choose a currency."
        return None, errors
    return (None if errors else data), errors


async def _form(
    request: Request,
    session: SessionDep,
    user_id: UUID,
    status: int,
    *,
    source: str = "BRL",
    target: str = "USD",
    amount: str = "",
    errors: dict[str, str] | None = None,
    alert: dict[str, str] | None = None,
) -> Response:
    context = {
        "source": pick_currency(source),
        "target": pick_currency(target),
        "amount": amount,
        "errors": errors or {},
        "alert": alert,
        "balances": (await wallet.balances(session, user_id)).balances,
        "clear_review": True,
    }
    response = render(request, "_fragments/convert_form.html", context, status=status)
    response.headers.update({"HX-Retarget": "#convert", "HX-Reswap": "outerHTML", ANSWER: "1"})
    return response


def _dialog(
    request: Request, quote: QuoteOut, key: str, status: int = 200, **context: Any
) -> Response:
    shown = {"quote": quote, "key": key, **context}
    response = render(request, "_fragments/price.html", shown, status=status)
    response.headers[ANSWER] = "1"
    return response


@router.get("/convert")
async def convert_page(
    request: Request, user_id: WebUserDep, session: SessionDep, currency: str = ""
) -> Response:
    source = pick_currency(currency)
    context: dict[str, Any] = {
        "source": source,
        "target": other_than(source),
        "amount": "",
        "errors": {},
        "balances": (await wallet.balances(session, user_id)).balances,
    }
    return render(request, "convert.html", context)


@router.post("/convert/review")
async def review(
    request: Request,
    user_id: WebUserDep,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    from_currency: Annotated[str, Form()] = "",
    to_currency: Annotated[str, Form()] = "",
    amount: Annotated[str, Form()] = "",
) -> Response:
    typed: dict[str, Any] = {"source": from_currency, "target": to_currency, "amount": amount}
    data, errors = _parse(from_currency, to_currency, amount)
    if data is None:
        return await _form(request, session, user_id, 422, errors=errors, **typed)
    try:
        quote = await fx.create_quote(session, user_id, data, now=clock.now(), settings=settings)
    except SameCurrency:
        errors = {"to_currency": "Choose another currency."}
        return await _form(request, session, user_id, 422, errors=errors, **typed)
    except AmountTooSmall:
        errors = {"amount": "This is too little to convert."}
        return await _form(request, session, user_id, 422, errors=errors, **typed)
    except RateLimited as exc:
        return await _throttled(request, session, user_id, exc, **typed)
    return _dialog(request, quote, new_key(), seconds=settings.quote_ttl_seconds)


async def _throttled(
    request: Request, session: SessionDep, user_id: UUID, exc: RateLimited, **typed: Any
) -> Response:
    wait = exc.headers["Retry-After"]
    alert = {"title": "Too many attempts", "text": retry_text(int(wait))}
    response = await _form(request, session, user_id, exc.status, alert=alert, **typed)
    response.headers["Retry-After"] = wait
    return response


def _doubt(outcome: Outcome) -> dict[str, Any]:
    """The dialog for an outcome that keeps the key. ``uncertain``: money may have moved."""
    match outcome.code:
        case "concurrent_update":
            title, text = "Not converted yet", "Another operation was running."
        case "idempotency_in_progress":
            title = "Still processing"
            text = "Check again in a moment. It will not be converted twice."
        case _:
            title = "We could not confirm this conversion"
            text = "Check again: it will not be converted twice."
    uncertain = title != "Not converted yet"
    return {
        "alert": {"title": title, "text": text},
        "uncertain": uncertain,
        "action": "Check again" if uncertain else "Try again",
    }


@router.post("/convert")
async def confirm(
    request: Request,
    user_id: WebUserDep,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    quote_id: Annotated[str, Form()] = "",
    idempotency_key: Annotated[str, Form()] = "",
) -> Response:
    try:
        quote = await fx.quote_of(session, user_id, UUID(quote_id))
    except (ValueError, QuoteNotFound):
        return await _form(request, session, user_id, 422, alert=EXPIRED)
    typed: dict[str, Any] = {
        "source": quote.from_currency,
        "target": quote.to_currency,
        "amount": format_amount(quote.from_cents),
    }
    if not is_key(idempotency_key):
        return await _form(request, session, user_id, 422, alert=EXPIRED, **typed)

    await session.commit()  # the run opens its own sessions: do not hold a second connection
    outcome = await settle(
        run_conversion(
            request, user_id=user_id, key=idempotency_key, body=ConversionIn(quote_id=quote.id)
        )
    )
    match outcome.code:
        case None:
            home = home_path(quote.to_currency)
            return Response(headers={"HX-Redirect": home, ANSWER: "1"})
        case "quote_expired":
            again = QuoteIn(
                from_currency=quote.from_currency,
                to_currency=quote.to_currency,
                amount_cents=quote.from_cents,
            )
            try:
                fresh = await fx.create_quote(
                    session, user_id, again, now=clock.now(), settings=settings
                )
            except RateLimited as exc:
                return await _throttled(request, session, user_id, exc, **typed)
            except AmountTooSmall:
                return await _form(request, session, user_id, 422, alert=EXPIRED, **typed)
            return _dialog(
                request,
                fresh,
                new_key(),
                422,
                alert=NEW_PRICE,
                action="Convert at this price",
                seconds=settings.quote_ttl_seconds,
            )
        case "quote_used" | "idempotency_key_reused":
            return await _form(request, session, user_id, outcome.status, alert=USED, **typed)
        case "insufficient_funds":
            errors = {"amount": "Your balance does not cover this conversion."}
            return await _form(request, session, user_id, outcome.status, errors=errors, **typed)
    return _dialog(request, quote, idempotency_key, outcome.status, **_doubt(outcome))
