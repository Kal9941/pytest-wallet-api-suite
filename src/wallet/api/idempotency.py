"""Run a money operation exactly once per Idempotency-Key.

Sessions are opened one after another, never two at once, so a burst of parallel
requests cannot hold the whole connection pool while waiting for a second connection.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from wallet.api.errors import PROBLEM_MEDIA_TYPE, AppError, problem_body
from wallet.core.config import Settings
from wallet.services import idempotency
from wallet.services.idempotency import Replay

IdempotencyKeyDep = Annotated[
    str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9_-]{8,64}$")
]

Operation = Callable[[AsyncSession, datetime], Awaitable[BaseModel]]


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
    fp = idempotency.fingerprint(request.method, request.url.path, payload.model_dump(mode="json"))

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
            await idempotency.complete(s, reserved, status_code, result)
            await s.commit()
    except AppError as exc:
        # A refusal is an outcome: store it so a retry gets the same answer.
        async with sessions() as s:
            await idempotency.complete(s, reserved, exc.status, problem_body(exc))
            await s.commit()
        raise
    except Exception:
        async with sessions() as s:
            await idempotency.release(s, reserved)
        raise
    return JSONResponse(result, status_code=status_code)
