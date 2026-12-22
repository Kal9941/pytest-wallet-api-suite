"""What the user reads for each stable error code."""

import math

_MESSAGES = {
    "invalid_credentials": "Email or password is incorrect.",
    "forbidden_origin": "This request did not come from this site. Open the page and try again.",
    "validation_error": "Something in this request is not valid. Go back and try again.",
}
_FALLBACK = "We could not complete this request. Go back and try again."


def message(code: str) -> str:
    return _MESSAGES.get(code, _FALLBACK)


def retry_text(seconds: int) -> str:
    amount, unit = (seconds, "second") if seconds < 60 else (math.ceil(seconds / 60), "minute")
    return f"Try again in {amount} {unit}{'' if amount == 1 else 's'}."
