"""The gate decides from ZAP's alerts and the API's own log: every reason to fail."""

from typing import Any

import pytest

from gate import Accepted, Alert, answers, operations, reasons, table
from minimums import MINIMUMS as MINIMUMS_IN_USE

pytestmark = pytest.mark.unit

SCHEMA: dict[str, Any] = {
    "paths": {
        "/health": {"get": {"responses": {"200": {}, "503": {}}}},
        "/v1/transfers": {"post": {"responses": {"201": {}, "500": {}, "503": {}}}},
        "/v1/transfers/{transfer_id}": {"get": {"responses": {"200": {}, "500": {}}}},
    }
}
KNOWN = operations(SCHEMA)
HEALTH, PAY, RECEIPT = "GET /health", "POST /v1/transfers", "GET /v1/transfers/{transfer_id}"
MINIMUMS = {HEALTH: 1, PAY: 3, RECEIPT: 1}
ANSWERED = {HEALTH: {200: 1}, PAY: {201: 1, 422: 2}, RECEIPT: {200: 1}}


def line(request: str, status: int, client: str = "172.20.0.5") -> str:
    return f'api-1  | INFO:     {client}:40312 - "{request} HTTP/1.1" {status} Whatever'


def alert(risk: str = "Low", operation: str = PAY) -> Alert:
    return Alert(rule="10021", name="Header missing", risk=risk, operation=operation)


def judge(
    alerts: tuple[Alert, ...] = (),
    answered: dict[str, dict[int, int]] = ANSWERED,
    minimums: dict[str, int] = MINIMUMS,
    accepted: tuple[Accepted, ...] = (),
) -> list[str]:
    return reasons(alerts, answered, KNOWN, minimums, accepted)


def test_operations_come_with_the_5xx_they_declare() -> None:
    """A 500 is always declared, and never fine."""
    assert KNOWN == {HEALTH: {503}, PAY: {503}, RECEIPT: set()}


def test_a_clean_scan_passes() -> None:
    assert judge() == []


@pytest.mark.parametrize("risk", ["Low", "Medium", "High"])
def test_an_alert_is_a_reason(risk: str) -> None:
    assert judge((alert(risk),)) == [f"{risk} alert 10021 on {PAY}: Header missing"]


def test_an_informational_alert_is_not() -> None:
    assert judge((alert("Informational"),)) == []


def test_the_same_alert_is_reported_once() -> None:
    assert len(judge((alert(), alert()))) == 1


def test_an_accepted_alert_passes_on_its_operation_only() -> None:
    accepted = (Accepted("10021", PAY, "why"),)
    assert judge((alert(),), accepted=accepted) == []
    assert judge((alert(), alert(operation=RECEIPT)), accepted=accepted) == [
        f"Low alert 10021 on {RECEIPT}: Header missing"
    ]


def test_an_accepted_alert_that_is_gone_must_leave_the_list() -> None:
    assert judge(accepted=(Accepted("10021", PAY, "why"),)) == [
        f"10021 on {PAY}: accepted but not found any more"
    ]


@pytest.mark.parametrize(
    ("operation", "status"), [(PAY, 500), (PAY, 502), (RECEIPT, 503), ("GET /v1/other", 500)]
)
def test_a_server_error_is_a_reason(operation: str, status: int) -> None:
    before = ANSWERED.get(operation, {})
    answered = ANSWERED | {operation: before | {status: 2}}
    assert judge(answered=answered) == [f"{operation}: answered {status}, 2 times"]


@pytest.mark.parametrize("operation", [HEALTH, PAY])
def test_a_declared_503_is_not(operation: str) -> None:
    assert judge(answered=ANSWERED | {operation: ANSWERED[operation] | {503: 1}}) == []


def test_an_operation_that_never_succeeded_was_not_reached() -> None:
    assert judge(answered=ANSWERED | {PAY: {422: 9}}) == [f"{PAY}: no 2xx answer"]


def test_a_throttled_request_does_not_count_as_an_attack() -> None:
    assert judge(answered=ANSWERED | {PAY: {201: 1, 422: 1, 429: 90}}) == [
        f"{PAY}: 2 requests got past the limits, at least 3 expected"
    ]


def test_a_declared_503_does_not_count_as_an_attack() -> None:
    """With antifraud down, no attack on a transfer would reach the code of the money."""
    assert judge(answered=ANSWERED | {PAY: {201: 1, 503: 90}}) == [
        f"{PAY}: 1 requests got past the limits, at least 3 expected"
    ]


def test_the_smoke_alone_never_meets_a_minimum() -> None:
    """It calls an operation 4 times at most, so a scan that attacked nothing is red."""
    assert min(MINIMUMS_IN_USE.values()) > 4


def test_an_operation_without_a_minimum_is_a_reason() -> None:
    assert judge(minimums={HEALTH: 1, PAY: 3}) == [f"{RECEIPT}: no minimum defined"]


def test_an_empty_log_fails_every_operation() -> None:
    assert judge(answered={}) == [f"{name}: never called" for name in KNOWN]


def test_answers_are_counted_by_operation() -> None:
    log = "\n".join(
        [
            line("POST /v1/transfers", 201),
            line("POST /v1/transfers?x=1", 422),
            line("POST /v1/transfers", 422),
            line("GET /v1/transfers/6f1c?y=%27", 200),
            line("GET /v1/transfers", 405),
            line("GET /health", 200, client="127.0.0.1"),  # Compose's healthcheck
            "api-1  | ERROR:    a traceback mentions GET /v1/transfers",
        ]
    )
    assert answers(log, KNOWN) == {
        PAY: {201: 1, 422: 2},
        RECEIPT: {200: 1},
        "GET /v1/transfers": {405: 1},
    }


def test_table_shows_what_each_operation_answered() -> None:
    lines = table(ANSWERED | {PAY: {201: 1, 422: 2, 429: 4, 500: 1}}, KNOWN, MINIMUMS).splitlines()
    assert lines[0] == "| Operation | Requests | 2xx | 4xx | 5xx | Throttled | Minimum |"
    assert lines[3] == f"| `{PAY}` | 8 | 1 | 2 | 1 | 4 | 3 |"
