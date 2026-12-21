import pytest

from wallet.core.money import BIGINT_MAX, DEPOSIT_MAX_CENTS, DEPOSIT_MIN_CENTS, TRANSFER_MIN_CENTS

pytestmark = pytest.mark.unit


def test_money_constants_match_the_spec() -> None:
    assert (DEPOSIT_MIN_CENTS, DEPOSIT_MAX_CENTS, TRANSFER_MIN_CENTS) == (100, 1_000_000, 1)
    assert BIGINT_MAX == 2**63 - 1
