"""Typed amounts become integer cents, or are refused: never guessed."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wallet.core.money import BIGINT_MAX
from wallet.web.money import AmountFormatError, format_brl, parse_brl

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
    assert parse_brl(typed) == cents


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
        parse_brl(typed)


@given(st.integers(min_value=0, max_value=BIGINT_MAX))
def test_format_then_parse_returns_the_same_cents(cents: int) -> None:
    assert parse_brl(format_brl(cents).removeprefix("R$ ")) == cents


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
    assert format_brl(cents, signed=signed) == text
