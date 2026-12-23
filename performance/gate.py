"""The performance gate: numbers in, reasons to fail out. It knows nothing about Locust."""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Limit:
    p95_ms: int
    min_requests: int


@dataclass(frozen=True)
class Measured:
    requests: int
    failures: int
    p50_ms: float
    p95_ms: float


def reasons(measured: Mapping[str, Measured], limits: Mapping[str, Limit]) -> list[str]:
    """Why this run does not pass; empty when it does. A run that measured nothing never passes."""
    found = []
    for route, limit in limits.items():
        result = measured.get(route)
        if result is None:
            found.append(f"{route}: not measured")
            continue
        if result.requests < limit.min_requests:
            found.append(
                f"{route}: {result.requests} requests, at least {limit.min_requests} expected"
            )
        if result.failures:
            found.append(f"{route}: {result.failures} of {result.requests} requests failed")
        if result.p95_ms > limit.p95_ms:
            found.append(
                f"{route}: p95 of {result.p95_ms:.0f} ms is above the limit of {limit.p95_ms} ms"
            )
    found += [f"{route}: no limit defined" for route in measured if route not in limits]
    return found


def table(measured: Mapping[str, Measured], limits: Mapping[str, Limit]) -> str:
    """The run as a Markdown table, for the job summary."""
    lines = [
        "| Route | Requests | Failures | p50 (ms) | p95 (ms) | Limit (ms) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for route, m in measured.items():
        limit = limits[route].p95_ms if route in limits else "none"
        lines.append(
            f"| {route} | {m.requests} | {m.failures} | {m.p50_ms:.0f} | {m.p95_ms:.0f} | {limit} |"
        )
    return "\n".join(lines)
