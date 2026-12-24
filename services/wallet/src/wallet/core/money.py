"""Money limits. All amounts are integer cents of their currency."""

from typing import Literal, get_args

Currency = Literal["BRL", "USD", "EUR"]
CURRENCIES: tuple[Currency, ...] = get_args(Currency)

DEPOSIT_MIN_CENTS = 100
DEPOSIT_MAX_CENTS = 1_000_000
TRANSFER_MIN_CENTS = 1
CONVERT_MIN_CENTS = 1
CONVERT_MAX_CENTS = 100_000_000
BIGINT_MAX = 9_223_372_036_854_775_807
