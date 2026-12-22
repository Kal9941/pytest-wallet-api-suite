import pytest

from wallet.core.keys import (
    classify_key,
    is_valid_alias,
    mask_email,
    normalize_alias,
    normalize_email,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("raw", ["  Kal@Example.COM ", "kal@example.com", "KAL@EXAMPLE.COM"])
def test_normalize_email_trims_and_lowercases(raw: str) -> None:
    assert normalize_email(raw) == "kal@example.com"


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("ab", False),
        ("abc", True),
        ("a" * 30, True),
        ("a" * 31, False),
        ("kal.9941_x", True),
        ("kal-9941", False),
        ("kal@x", False),
        ("kál", False),
        ("", False),
    ],
)
def test_alias_boundaries_and_charset(value: str, ok: bool) -> None:
    assert is_valid_alias(value) is ok


def test_normalize_alias_trims_and_lowercases() -> None:
    assert normalize_alias("  Kal.Monteiro ") == "kal.monteiro"


@pytest.mark.parametrize(
    ("email", "masked"),
    [("kal@example.com", "k***@example.com"), ("a@x.io", "a***@x.io")],
)
def test_mask_email_keeps_first_char_and_domain(email: str, masked: str) -> None:
    assert mask_email(email) == masked


def test_classify_key_routes_by_at_sign() -> None:
    assert classify_key(" Kal@Example.com ") == ("email", "kal@example.com")
    assert classify_key(" Kal.M ") == ("alias", "kal.m")


def test_normalize_email_applies_nfc() -> None:
    assert normalize_email("JOSE\u0301@example.com") == "jos\u00e9@example.com"
