"""Money text to integer cents and back, in one format for every currency. No float, no guessing."""

import re

from wallet.core.money import CURRENCIES, Currency

_AMOUNT = re.compile(r"((?:[1-9][0-9]{0,2}(?:\.[0-9]{3})+|[0-9]+))(?:,([0-9]{2}))?")
_MAX_DIGITS = 19  # as many as the largest BIGINT; the schemas decide the real limits
_MINUS = "\u2212"

SYMBOLS: dict[Currency, str] = {"BRL": "R$", "USD": "US$", "EUR": "€"}
NAMES: dict[Currency, str] = {"BRL": "Real", "USD": "Dollar", "EUR": "Euro"}


class AmountFormatError(ValueError):
    """The text is not an amount in the format 1.234,56."""


def pick_currency(text: str) -> Currency:
    """For what is only shown. Money never moves in a currency that was guessed."""
    return next((c for c in CURRENCIES if c == text), "BRL")


def parse_amount(text: str) -> int:
    match = _AMOUNT.fullmatch(text.strip())
    if match is None:
        raise AmountFormatError
    digits = match[1].replace(".", "") + (match[2] or "00")
    if len(digits.lstrip("0")) > _MAX_DIGITS:
        raise AmountFormatError
    return int(digits)


def format_amount(cents: int) -> str:
    units, rest = divmod(abs(cents), 100)
    return f"{units:,}".replace(",", ".") + f",{rest:02d}"


def format_money(cents: int, currency: Currency, *, signed: bool = False) -> str:
    sign = _MINUS if cents < 0 else "+" if signed and cents > 0 else ""
    return f"{sign}{SYMBOLS[currency]} {format_amount(cents)}"


def price_line(source: Currency, target: Currency, rate: str) -> str:
    """The API's rate, a decimal with a point, as people read it here."""
    return f"{format_money(100, target)} = {SYMBOLS[source]} {rate.replace('.', ',')}"
