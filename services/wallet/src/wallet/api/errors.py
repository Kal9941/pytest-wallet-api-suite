"""RFC 9457 problem details for every error response."""

import logging
from collections.abc import Mapping
from typing import Any, ClassVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from wallet.core.headers import SECURITY_HEADERS

logger = logging.getLogger("wallet")

PROBLEM_MEDIA_TYPE = "application/problem+json"
TYPE_BASE = "https://errors.wallet.local/"


class AppError(Exception):
    status = 500
    code = "internal_error"
    title = "Internal error"
    detail = "An unexpected error occurred."
    default_headers: ClassVar[dict[str, str]] = {}
    # False: the request had no outcome, so its Idempotency-Key is released, not answered.
    stored: ClassVar[bool] = True

    def __init__(self, detail: str | None = None, *, headers: dict[str, str] | None = None) -> None:
        if detail is not None:
            self.detail = detail
        self.headers = {**self.default_headers, **(headers or {})}
        super().__init__(self.detail)


class Unauthorized(AppError):
    status, code, title = 401, "unauthorized", "Unauthorized"
    detail = "A valid access token is required."


class InvalidCredentials(AppError):
    status, code, title = 401, "invalid_credentials", "Invalid credentials"
    detail = "Email or password is incorrect."


class InvalidRefreshToken(AppError):
    status, code, title = 401, "invalid_refresh_token", "Invalid refresh token"
    detail = "The refresh token is unknown, expired or revoked."


class TokenReused(AppError):
    status, code, title = 401, "token_reused", "Refresh token reused"
    detail = "This refresh token was already used; the session was revoked."


class EmailTaken(AppError):
    status, code, title = 409, "email_taken", "Email already registered"
    detail = "An account with this email already exists."


class AliasTaken(AppError):
    status, code, title = 409, "alias_taken", "Alias already taken"
    detail = "This alias is already in use."


class KeyNotFound(AppError):
    status, code, title = 404, "key_not_found", "Key not found"
    detail = "No account uses this key."


class TransferNotFound(AppError):
    """Also the answer for someone else's transfer: a 403 would confirm that the id exists."""

    status, code, title = 404, "transfer_not_found", "Transfer not found"
    detail = "No transfer with this id is visible to you."


class SelfTransfer(AppError):
    status, code, title = 422, "self_transfer", "Self transfer"
    detail = "You cannot transfer to your own key."


class InsufficientFunds(AppError):
    status, code, title = 422, "insufficient_funds", "Insufficient funds"
    detail = "The balance does not cover this amount."


class IdempotencyKeyReused(AppError):
    status, code, title = 422, "idempotency_key_reused", "Idempotency key reused"
    detail = "This Idempotency-Key was already used with a different request."


class IdempotencyInProgress(AppError):
    status, code, title = 409, "idempotency_in_progress", "Request in progress"
    detail = "A request with this Idempotency-Key is still being processed; retry shortly."
    default_headers: ClassVar[dict[str, str]] = {"Retry-After": "1"}


class DailyLimitExceeded(AppError):
    status, code, title = 422, "daily_limit_exceeded", "Daily limit exceeded"
    detail = "This transfer would exceed today's transfer limit (São Paulo calendar day)."


class TransferDenied(AppError):
    """The client is not told which rule matched: that would teach how to avoid it."""

    status, code, title = 422, "transfer_denied", "Transfer denied"
    detail = "This transfer was refused by the security checks."


class AntifraudUnavailable(AppError):
    status, code, title = 503, "antifraud_unavailable", "Security checks unavailable"
    detail = "The transfer could not be checked and was not made; retry with the same key."
    default_headers: ClassVar[dict[str, str]] = {"Retry-After": "5"}
    stored = False


class SameCurrency(AppError):
    status, code, title = 422, "same_currency", "Same currency"
    detail = "Choose two different currencies."


class AmountTooSmall(AppError):
    status, code, title = 422, "amount_too_small", "Amount too small"
    detail = "This amount would buy less than one cent of the other currency."


class QuoteNotFound(AppError):
    """Also the answer for someone else's quote."""

    status, code, title = 404, "quote_not_found", "Quote not found"
    detail = "No quote with this id is visible to you."


class QuoteUsed(AppError):
    status, code, title = 422, "quote_used", "Quote already used"
    detail = "This quote was already converted; ask for a new one."


class QuoteExpired(AppError):
    status, code, title = 422, "quote_expired", "Quote expired"
    detail = "This price is no longer held; ask for a new quote."


class ConcurrentUpdate(AppError):
    status, code, title = 409, "concurrent_update", "Concurrent update"
    detail = "Another operation changed this wallet at the same time; retry the request."
    default_headers: ClassVar[dict[str, str]] = {"Retry-After": "1"}


class RateLimited(AppError):
    status, code, title = 429, "rate_limited", "Too many requests"
    detail = "Too many attempts; retry later."

    def __init__(self, retry_after: int) -> None:
        super().__init__(headers={"Retry-After": str(retry_after)})


class InvalidCursor(AppError):
    status, code, title = 422, "invalid_cursor", "Invalid cursor"
    detail = "The pagination cursor is malformed."


def _body(status: int, code: str, title: str, detail: str) -> dict[str, Any]:
    return {
        "type": TYPE_BASE + code,
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
    }


def problem_body(exc: AppError) -> dict[str, Any]:
    """The exact body the AppError handler sends (also stored for idempotent replays)."""
    return _body(exc.status, exc.code, exc.title, exc.detail)


def problem(
    status: int,
    code: str,
    title: str,
    detail: str,
    headers: Mapping[str, str] | None = None,
    **extra: object,
) -> JSONResponse:
    return JSONResponse(
        {**_body(status, code, title, detail), **extra},
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


_HTTP_CODES = {
    400: ("bad_request", "Bad request"),
    404: ("not_found", "Not found"),
    405: ("method_not_allowed", "Method not allowed"),
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return problem(exc.status, exc.code, exc.title, exc.detail, headers=exc.headers or None)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()]
        return problem(
            422, "validation_error", "Validation error", "The request is invalid.", errors=errors
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code, title = _HTTP_CODES.get(exc.status_code, ("http_error", "HTTP error"))
        # The headers matter: a 405 must say what is allowed (RFC 9110).
        return problem(exc.status_code, code, title, str(exc.detail), headers=exc.headers)

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Logged with the traceback; the client never sees internal details.
        logger.exception("unhandled error on %s %s", request.method, request.url.path)
        return problem(
            500, AppError.code, AppError.title, AppError.detail, headers=SECURITY_HEADERS
        )
