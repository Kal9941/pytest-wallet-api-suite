"""Conversion between currencies: one division, always down, and the rest accounted for."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wallet.core.fx import BRL_MICROS, Converted, brl_equivalent, convert, rate_text
from wallet.core.money import CONVERT_MAX_CENTS, CONVERT_MIN_CENTS

pytestmark = pytest.mark.unit

USD, EUR = 5_432_100, 6_321_000
amounts = st.integers(CONVERT_MIN_CENTS, CONVERT_MAX_CENTS)
rates = st.integers(1_000, 1_000_000_000)


@pytest.mark.parametrize(
    ("cents", "rate_from", "rate_to", "expected"),
    [
        (10_000, BRL_MICROS, USD, Converted(1_840, 4_936_000)),
        (1, BRL_MICROS, USD, Converted(0, 1_000_000)),
        (100, USD, BRL_MICROS, Converted(543, 210_000)),
        # Rounding to reais on the way (R$ 3,85) would give 60.
        (71, USD, EUR, Converted(61, 98_100)),
        (7, USD, USD, Converted(7, 0)),
    ],
)
def test_known_conversions(cents: int, rate_from: int, rate_to: int, expected: Converted) -> None:
    assert convert(cents, rate_from, rate_to) == expected


@given(cents=amounts, rate_from=rates, rate_to=rates)
def test_nothing_is_created_or_lost(cents: int, rate_from: int, rate_to: int) -> None:
    got = convert(cents, rate_from, rate_to)
    assert cents * rate_from == got.to_cents * rate_to + got.remainder
    assert 0 <= got.remainder < rate_to


@given(cents=amounts, more=amounts, rate_from=rates, rate_to=rates)
def test_more_money_never_gives_less(cents: int, more: int, rate_from: int, rate_to: int) -> None:
    low, high = sorted((cents, more))
    first, second = convert(low, rate_from, rate_to), convert(high, rate_from, rate_to)
    assert first.to_cents <= second.to_cents


@given(cents=amounts, rate_from=rates, rate_to=rates)
def test_a_round_trip_never_gains(cents: int, rate_from: int, rate_to: int) -> None:
    there = convert(cents, rate_from, rate_to).to_cents
    assert convert(there, rate_to, rate_from).to_cents <= cents


@pytest.mark.parametrize(
    ("cents", "rate", "expected"),
    [(1, USD, 6), (100, BRL_MICROS, 100), (1_840, USD, 9_996), (1_841, USD, 10_001)],
)
def test_equivalent_in_reais_rounds_up(cents: int, rate: int, expected: int) -> None:
    assert brl_equivalent(cents, rate) == expected


@given(cents=amounts, rate=rates)
def test_equivalent_is_less_than_one_cent_above_the_exact_value(cents: int, rate: int) -> None:
    exact_micros = cents * rate
    assert 0 <= brl_equivalent(cents, rate) * BRL_MICROS - exact_micros < BRL_MICROS


@pytest.mark.parametrize(
    ("rate_from", "rate_to", "expected"),
    [
        (BRL_MICROS, USD, "5.4321"),
        (USD, BRL_MICROS, "0.1840"),
        (USD, EUR, "1.1636"),
        (EUR, EUR, "1.0000"),
    ],
)
def test_rate_text_is_the_price_of_one_unit(rate_from: int, rate_to: int, expected: str) -> None:
    assert rate_text(rate_from, rate_to) == expected
