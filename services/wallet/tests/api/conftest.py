from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI

from tests.fakes import FakeClock

START = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clean(clean_db: None) -> None:
    """Truncate every table after each test in this package."""


@pytest.fixture(autouse=True)
def clock(app: FastAPI) -> Iterator[FakeClock]:
    """Every API test starts at 2026-12-21 15:00 UTC (12:00 in São Paulo)."""
    fake = FakeClock(START)
    previous = app.state.clock
    app.state.clock = fake
    yield fake
    app.state.clock = previous
