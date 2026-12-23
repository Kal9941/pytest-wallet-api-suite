"""The gate decides from numbers alone: every reason to fail, and the edges that pass."""

import pytest

from gate import Limit, Measured, reasons, table

pytestmark = pytest.mark.unit

LIMITS = {"balance": Limit(p95_ms=100, min_requests=50)}


def measured(requests: int = 50, failures: int = 0, p95_ms: float = 100) -> dict[str, Measured]:
    return {"balance": Measured(requests, failures, p50_ms=10, p95_ms=p95_ms)}


def test_at_the_limits_it_passes() -> None:
    assert reasons(measured(), LIMITS) == []


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (measured(p95_ms=101), "balance: p95 of 101 ms is above the limit of 100 ms"),
        (measured(failures=1), "balance: 1 of 50 requests failed"),
        (measured(requests=49), "balance: 49 requests, at least 50 expected"),
        ({}, "balance: not measured"),
    ],
    ids=["slow", "failed", "too-few", "missing"],
)
def test_each_problem_is_a_reason(result: dict[str, Measured], reason: str) -> None:
    assert reasons(result, LIMITS) == [reason]


def test_a_route_without_a_limit_is_a_reason() -> None:
    result = measured() | {"receipt": Measured(50, 0, p50_ms=10, p95_ms=10)}
    assert reasons(result, LIMITS) == ["receipt: no limit defined"]


def test_nothing_measured_fails_every_route() -> None:
    limits = LIMITS | {"login": Limit(p95_ms=100, min_requests=50)}
    assert reasons({}, limits) == ["balance: not measured", "login: not measured"]


def test_every_problem_of_a_route_is_reported() -> None:
    assert len(reasons(measured(failures=2, p95_ms=300), LIMITS)) == 2


def test_table_shows_each_route_next_to_its_limit() -> None:
    lines = table(measured(p95_ms=42.4), LIMITS).splitlines()
    assert lines[0] == "| Route | Requests | Failures | p50 (ms) | p95 (ms) | Limit (ms) |"
    assert lines[2:] == ["| balance | 50 | 0 | 10 | 42 | 100 |"]
