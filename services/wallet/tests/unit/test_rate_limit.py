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
    signup_bucket,
    signup_policy,
)

pytestmark = pytest.mark.unit

START = datetime(2026, 12, 21, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize(("elapsed", "expected"), [(0, 900), (1, 899), (899.5, 1), (900, 1)])
def test_seconds_left_rounds_up_and_is_never_zero(elapsed: float, expected: int) -> None:
    now = START + timedelta(seconds=elapsed)
    assert seconds_left(START, timedelta(seconds=900), now) == expected


def test_login_bucket_uses_the_normalized_email() -> None:
    assert login_bucket("  KAL@Example.com ") == "login:kal@example.com"


@pytest.mark.parametrize(
    ("host", "bucket"),
    [
        ("203.0.113.9", "signup:203.0.113.9"),
        ("::ffff:203.0.113.9", "signup:203.0.113.9"),
        ("2001:db8:1:2:aaaa::1", "signup:2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::2", "signup:2001:db8:1:2::/64"),
        (None, "signup:unknown"),
        ("not-an-address", "signup:unknown"),
    ],
)
def test_signup_bucket_is_one_per_network_a_person_holds(host: str | None, bucket: str) -> None:
    assert signup_bucket(host) == bucket


def test_default_policies(settings_stub: Settings) -> None:
    assert login_policy(settings_stub) == Policy(5, timedelta(minutes=15))
    assert lookup_policy(settings_stub) == Policy(30, timedelta(minutes=1))
    assert signup_policy(settings_stub) == Policy(30, timedelta(hours=1))


def test_each_refusal_carries_its_own_retry_after() -> None:
    first, second = RateLimited(42), RateLimited(7)
    assert first.headers == {"Retry-After": "42"}
    assert second.headers == {"Retry-After": "7"}
    assert (first.status, first.code) == (429, "rate_limited")
    assert IdempotencyInProgress().headers == {"Retry-After": "1"}
