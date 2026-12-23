"""Run a money operation exactly once per Idempotency-Key.

Sessions are opened one after another, never two at once, so a burst of parallel
requests cannot hold the whole connection pool while waiting for a second connection.
"""

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from wallet.api.errors import (
    PROBLEM_MEDIA_TYPE,
    AppError,
    ConcurrentUpdate,
    IdempotencyInProgress,
    problem_body,
)
from wallet.api.openapi import (
    Responses,
    bad_request,
    problem_response,
    rate_limited,
    receipt_link,
    unauthorized,
)
from wallet.core.config import Settings
from wallet.db.errors import sqlstate
from wallet.services import idempotency
from wallet.services.idempotency import Replay

IdempotencyKeyDep = Annotated[
    str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_-]{8,64}$")
]

logger = logging.getLogger("wallet")


def _replayable(response: dict[str, Any]) -> dict[str, Any]:
    """Declare the header of a stored answer: a success, or a refusal by the operation itself."""
    return {
        **response,
        "headers": {
            "Idempotent-Replayed": {
                "description": "`true` when this is the stored answer of an earlier request "
                "with the same key.",
                "schema": {"type": "string", "enum": ["true"]},
            }
        },
    }


# OpenAPI metadata for the idempotent money routes (RFC 9457 bodies, stable `code`s).
IDEMPOTENT_RESPONSES: Responses = {
    201: _replayable({}),
    **bad_request(),
    **unauthorized(),
    409: problem_response(
        "`idempotency_in_progress`: a request with this key is still running "
        "(retry after `Retry-After`).",
        retry_after=True,
    ),
    422: problem_response(
        "`validation_error` (body or `Idempotency-Key` header), or "
        "`idempotency_key_reused` (same key, different request)."
    ),
}
TRANSFER_RESPONSES: Responses = {
    201: _replayable({"links": receipt_link("$response.body#/id")}),
    **bad_request(),
    **unauthorized(),
    404: _replayable(problem_response("`key_not_found`: no account uses this key.")),
    409: problem_response(
        "`idempotency_in_progress` (same key still running) or "
        "`concurrent_update` (retry after `Retry-After`).",
        retry_after=True,
    ),
    422: _replayable(
        problem_response(
            "`validation_error`, `idempotency_key_reused`, `self_transfer`, "
            "`transfer_denied` (security checks), `insufficient_funds` or "
            "`daily_limit_exceeded` (R$ 5.000 per São Paulo day)."
        )
    ),
    503: problem_response(
        "`antifraud_unavailable`: the security checks could not answer and no money moved; "
        "retry with the same key after `Retry-After`. Never stored or replayed.",
        retry_after=True,
    ),
    **rate_limited("30 key lookups per minute, transfers included; never stored or replayed."),
}
CONVERSION_RESPONSES: Responses = {
    201: _replayable({}),
    **bad_request(),
    **unauthorized(),
    404: _replayable(problem_response("`quote_not_found`: it does not exist or is not yours.")),
    409: problem_response(
        "`idempotency_in_progress` (same key still running) or "
        "`concurrent_update` (retry after `Retry-After`).",
        retry_after=True,
    ),
    422: _replayable(
        problem_response(
            "`validation_error`, `idempotency_key_reused`, `quote_used`, "
            "`quote_expired` (60 seconds) or `insufficient_funds`."
        )
    ),
}

Operation = Callable[[AsyncSession, datetime], Awaitable[BaseModel]]

RETRYABLE_SQLSTATES = {"40P01", "40001"}  # deadlock detected, serialization failure


def is_retryable_db_error(exc: BaseException) -> bool:
    return isinstance(exc, DBAPIError) and sqlstate(exc) in RETRYABLE_SQLSTATES


def request_payload(model: BaseModel) -> dict[str, Any]:
    """What identifies a request. The default currency is left out: a request without one must
    hash as it did before there were others, or a retry across the upgrade would be refused."""
    payload = model.model_dump(mode="json")
    if payload.get("currency") == "BRL":
        del payload["currency"]
    return payload


async def run_idempotent(
    request: Request,
    *,
    user_id: UUID,
    key: str,
    payload: BaseModel,
    status_code: int,
    operation: Operation,
) -> JSONResponse:
    sessions: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    settings: Settings = request.app.state.settings
    now: datetime = request.app.state.clock.now()
    fp = idempotency.fingerprint(request.method, request.url.path, request_payload(payload))

    async with sessions() as s:
        reserved = await idempotency.reserve(
            s, user_id=user_id, key=key, fingerprint=fp, now=now, settings=settings
        )
    if isinstance(reserved, Replay):
        return JSONResponse(
            reserved.body,
            status_code=reserved.status,
            headers={"Idempotent-Replayed": "true"},
            media_type=PROBLEM_MEDIA_TYPE if reserved.status >= 400 else None,
        )

    try:
        async with sessions() as s:
            result = (await operation(s, now)).model_dump(mode="json")
            if not await idempotency.complete(s, reserved, status_code, result):
                # Our lease expired and another request owns the key now: undo the money.
                await s.rollback()
                superseded = True
            else:
                await s.commit()
                superseded = False
        if superseded:
            raise IdempotencyInProgress
    except IdempotencyInProgress:
        raise
    except AppError as exc:
        if not exc.stored:  # not an outcome: free the key, so that a retry runs again
            try:
                async with sessions() as s:
                    await idempotency.release(s, reserved)
            except Exception:
                logger.exception("could not release an idempotency key; its lease will end")
            raise
        # A refusal is an outcome: store it so a retry gets the same answer.
        try:
            async with sessions() as s:
                await idempotency.complete(s, reserved, exc.status, problem_body(exc))
                await s.commit()
        except Exception:
            # The refusal is still true: answer it. The key stays "processing" and is
            # re-run after its lease, deciding again on fresh data.
            logger.exception("could not store the refusal for an idempotency key")
        raise
    except Exception as exc:
        async with sessions() as s:
            await idempotency.release(s, reserved)
        if is_retryable_db_error(exc):
            raise ConcurrentUpdate from exc
        raise
    return JSONResponse(result, status_code=status_code)
