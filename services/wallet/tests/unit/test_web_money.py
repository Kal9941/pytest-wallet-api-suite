"""Typed amounts become integer cents, or are refused: never guessed."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wallet.core.money import BIGINT_MAX, Currency
from wallet.web.money import (
    AmountFormatError,
    format_money,
    parse_amount,
    pick_currency,
    price_line,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("typed", "cents"),
    [
        ("1234", 123_400),
        ("1.234", 123_400),
        ("1234,56", 123_456),
        ("1.234,56", 123_456),
        (" 10 ", 1_000),
        ("0,01", 1),
        ("1.234.567,89", 123_456_789),
    ],
)
def test_parse_accepts_brazilian_amounts(typed: str, cents: int) -> None:
    assert parse_amount(typed) == cents


@pytest.mark.parametrize(
    "typed",
    [
        "",
        " ",
        "1234.56",
        "1,234.56",
        "12.34",
        "10,5",
        "10,555",
        "-1",
        "+1",
        "1 000",
        "abc",
        "R$ 10",
        "1.23.456",
        "0.100",
        "\u0663",  # an Arabic-Indic digit: str.isdigit() would take it
        "1e3",
        "9" * 21,
    ],
)
def test_parse_refuses_ambiguous_or_foreign_text(typed: str) -> None:
    with pytest.raises(AmountFormatError):
        parse_amount(typed)


@given(st.integers(min_value=0, max_value=BIGINT_MAX))
def test_format_then_parse_returns_the_same_cents(cents: int) -> None:
    assert parse_amount(format_money(cents, "BRL").removeprefix("R$ ")) == cents


@pytest.mark.parametrize(
    ("cents", "signed", "text"),
    [
        (248_035, False, "R$ 2.480,35"),
        (0, False, "R$ 0,00"),
        (32_000, True, "+R$ 320,00"),
        (-4_590, True, "\u2212R$ 45,90"),
    ],
)
def test_format_signs(cents: int, signed: bool, text: str) -> None:
    assert format_money(cents, "BRL", signed=signed) == text


@pytest.mark.parametrize(
    ("currency", "text"), [("BRL", "R$ 1.234,56"), ("USD", "US$ 1.234,56"), ("EUR", "€ 1.234,56")]
)
def test_every_currency_is_written_the_same_way(currency: Currency, text: str) -> None:
    assert format_money(123_456, currency) == text


@pytest.mark.parametrize(
    ("typed", "chosen"),
    [("USD", "USD"), ("EUR", "EUR"), ("usd", "BRL"), ("JPY", "BRL"), ("", "BRL")],
)
def test_an_address_with_an_unknown_currency_shows_reais(typed: str, chosen: str) -> None:
    assert pick_currency(typed) == chosen


def test_price_line_names_both_currencies() -> None:
    assert price_line("BRL", "USD", "5.4321") == "US$ 1,00 = R$ 5,4321"
