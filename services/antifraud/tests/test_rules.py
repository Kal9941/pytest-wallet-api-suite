import pytest

from antifraud.rules import assess

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("amount", "age", "first", "reasons"),
    [
        (100_001, 86_399, False, ["new_account_high_amount"]),
        (100_000, 86_399, False, []),
        (100_001, 86_400, False, []),
        (300_001, 86_400, True, ["first_transfer_high_amount"]),
        (300_000, 86_400, True, []),
        (300_001, 86_400, False, []),
        (300_001, 0, True, ["new_account_high_amount", "first_transfer_high_amount"]),
        (2**63 - 1, 86_400, False, []),
    ],
)
def test_rules_at_their_boundaries(amount: int, age: int, first: bool, reasons: list[str]) -> None:
    assert assess(amount, age, first) == reasons
