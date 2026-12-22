"""Dates are shown on the São Paulo calendar, where the daily limit also turns."""

from datetime import UTC, datetime

import pytest

from wallet.web.dates import format_instant, format_when

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("instant", "text"),
    [
        (datetime(2026, 12, 21, 17, 5, tzinfo=UTC), "Yesterday, 14:05"),
        (datetime(2026, 12, 22, 3, 0, tzinfo=UTC), "Today, 00:00"),
        (datetime(2026, 12, 22, 2, 59, tzinfo=UTC), "Yesterday, 23:59"),
    ],
)
def test_when_uses_the_sao_paulo_day(instant: datetime, text: str) -> None:
    assert format_when(instant, NOW) == text


@pytest.mark.parametrize(
    ("instant", "text"),
    [
        (datetime(2026, 12, 21, 2, 58, tzinfo=UTC), "20 Dec, 23:58"),
        (datetime(2025, 12, 20, 14, 30, tzinfo=UTC), "20 Dec 2025, 11:30"),
    ],
)
def test_when_shows_the_year_only_for_other_years(instant: datetime, text: str) -> None:
    assert format_when(instant, NOW) == text


def test_instant_text() -> None:
    assert format_instant(datetime(2026, 12, 22, 17, 32, tzinfo=UTC)) == "22 Dec 2026, 14:32"
