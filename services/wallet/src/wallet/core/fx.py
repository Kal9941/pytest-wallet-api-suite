"""Currency conversion with integers only.

A rate is ``brl_micros``: millionths of a real for one unit of the currency. A conversion has a
single division, so it rounds once, always down, and what is left over is returned with it.
"""

from dataclasses import dataclass

BRL_MICROS = 1_000_000
_DISPLAY = 10_000


@dataclass(frozen=True)
class Converted:
    """``from_cents * rate_from == to_cents * rate_to + remainder``, exactly."""

    to_cents: int
    remainder: int


def convert(from_cents: int, rate_from: int, rate_to: int) -> Converted:
    return Converted(*divmod(from_cents * rate_from, rate_to))


def brl_equivalent(cents: int, rate: int) -> int:
    """Cents of real, rounded up: many tiny transfers must not slip under a limit."""
    return -(-cents * rate // BRL_MICROS)


def rate_text(rate_from: int, rate_to: int) -> str:
    """The price of one unit of the target currency. For people only: nothing computes with it."""
    units, rest = divmod(rate_to * _DISPLAY // rate_from, _DISPLAY)
    return f"{units}.{rest:04d}"
