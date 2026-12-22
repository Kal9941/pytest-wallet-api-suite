"""Brazilian money text to integer cents and back. No float, no guessing."""

import re

_AMOUNT = re.compile(r"((?:[1-9][0-9]{0,2}(?:\.[0-9]{3})+|[0-9]+))(?:,([0-9]{2}))?")
_MAX_DIGITS = 19  # as many as the largest BIGINT; the schemas decide the real limits
_MINUS = "\u2212"


class AmountFormatError(ValueError):
    """The text is not an amount in the format 1.234,56."""


def parse_brl(text: str) -> int:
    match = _AMOUNT.fullmatch(text.strip())
    if match is None:
        raise AmountFormatError
    digits = match[1].replace(".", "") + (match[2] or "00")
    if len(digits.lstrip("0")) > _MAX_DIGITS:
        raise AmountFormatError
    return int(digits)


def format_brl(cents: int, *, signed: bool = False) -> str:
    reais, rest = divmod(abs(cents), 100)
    sign = _MINUS if cents < 0 else "+" if signed and cents > 0 else ""
    return f"{sign}R$ {reais:,}".replace(",", ".") + f",{rest:02d}"
