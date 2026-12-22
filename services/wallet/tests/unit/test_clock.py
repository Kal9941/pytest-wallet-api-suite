from datetime import UTC, date, datetime, timedelta

import pytest

from wallet.core.clock import SystemClock, business_date

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("instant", "expected"),
    [
        (datetime(2026, 12, 22, 2, 59, 59, tzinfo=UTC), date(2026, 12, 21)),
        (datetime(2026, 12, 22, 3, 0, 0, tzinfo=UTC), date(2026, 12, 22)),
    ],
)
def test_business_date_uses_sao_paulo(instant: datetime, expected: date) -> None:
    assert business_date(instant) == expected


def test_system_clock_is_aware_utc() -> None:
    assert SystemClock().now().utcoffset() == timedelta(0)
