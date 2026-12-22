from datetime import UTC, datetime, timedelta

import pytest

from wallet.api.errors import IdempotencyInProgress, RateLimited
from wallet.core.config import Settings
from wallet.services.rate_limit import (
    Policy,
    login_bucket,
    login_policy,
    lookup_policy,
    seconds_left,
)

pytestmark = pytest.mark.unit

START = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize(("elapsed", "expected"), [(0, 900), (1, 899), (899.5, 1), (900, 1)])
def test_seconds_left_rounds_up_and_is_never_zero(elapsed: float, expected: int) -> None:
    now = START + timedelta(seconds=elapsed)
    assert seconds_left(START, timedelta(seconds=900), now) == expected


def test_login_bucket_uses_the_normalized_email() -> None:
    assert login_bucket("  KAL@Example.com ") == "login:kal@example.com"


def test_default_policies(settings_stub: Settings) -> None:
    assert login_policy(settings_stub) == Policy(5, timedelta(minutes=15))
    assert lookup_policy(settings_stub) == Policy(30, timedelta(minutes=1))


def test_each_refusal_carries_its_own_retry_after() -> None:
    first, second = RateLimited(42), RateLimited(7)
    assert first.headers == {"Retry-After": "42"}
    assert second.headers == {"Retry-After": "7"}
    assert (first.status, first.code) == (429, "rate_limited")
    assert IdempotencyInProgress().headers == {"Retry-After": "1"}
