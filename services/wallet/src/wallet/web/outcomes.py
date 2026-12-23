"""What a money operation answered, and what the user reads about it."""

import json
import logging
import math
import re
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from fastapi.responses import JSONResponse

from wallet.api.errors import AppError, Unauthorized

logger = logging.getLogger("wallet")

# On every answer to a money form that the page may trust. Anything else (a crash before the
# route, a proxy's 502) says nothing about the money, so app.js keeps the form and its key.
ANSWER = "Wallet-Answer"

_KEY = re.compile(r"[A-Za-z0-9_-]{8,64}")
_MESSAGES = {
    "invalid_credentials": "Email or password is incorrect.",
    "forbidden_origin": "This request did not come from this site. Open the page and try again.",
    "transfer_not_found": "It does not exist, or it is not visible to you.",
    "bad_request": "This form could not be read. Go back and try again.",
    "validation_error": "Something in this request is not valid. Go back and try again.",
}
_FALLBACK = "We could not complete this request. Go back and try again."


@dataclass(frozen=True)
class Outcome:
    status: int
    code: str | None  # None on success
    body: dict[str, Any]
    retry_after: int | None


async def settle(call: Awaitable[JSONResponse]) -> Outcome:
    """Read an idempotent run: it raises a refusal the first time and returns it on a replay.

    A crash is an outcome too: nobody knows whether money moved, so the page must keep the key.
    A lost session is not: it propagates, and the route sends the user to login.
    """
    try:
        response = await call
    except Unauthorized:
        raise
    except AppError as exc:
        wait = exc.headers.get("Retry-After")
        return Outcome(exc.status, exc.code, {}, int(wait) if wait else None)
    except Exception:
        logger.exception("a money operation crashed; its outcome is unknown to the user")
        return Outcome(500, AppError.code, {}, None)
    body: dict[str, Any] = json.loads(bytes(response.body))
    if response.status_code >= 400:
        return Outcome(response.status_code, body["code"], {}, None)
    return Outcome(response.status_code, None, body, None)


def new_key() -> str:
    return uuid4().hex


def is_key(value: str) -> bool:
    """The same rule as the API's Idempotency-Key header."""
    return _KEY.fullmatch(value) is not None


def message(code: str) -> str:
    return _MESSAGES.get(code, _FALLBACK)


def retry_text(seconds: int) -> str:
    amount, unit = (seconds, "second") if seconds < 60 else (math.ceil(seconds / 60), "minute")
    return f"Try again in {amount} {unit}{'' if amount == 1 else 's'}."
