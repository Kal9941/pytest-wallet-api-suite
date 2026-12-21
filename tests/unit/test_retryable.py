from types import SimpleNamespace

import pytest
from sqlalchemy.exc import DBAPIError

from wallet.api.idempotency import is_retryable_db_error

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("sqlstate", "expected"), [("40P01", True), ("40001", True), ("23514", False)]
)
def test_is_retryable_db_error(sqlstate: str, expected: bool) -> None:
    exc = DBAPIError("stmt", None, Exception())
    exc.orig = SimpleNamespace(sqlstate=sqlstate)  # type: ignore[assignment]
    assert is_retryable_db_error(exc) is expected


def test_other_errors_are_not_retryable() -> None:
    assert is_retryable_db_error(ValueError("x")) is False
