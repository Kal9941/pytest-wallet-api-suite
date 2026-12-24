"""The gate of the security scan: alerts and answers in, reasons to fail out.

It knows nothing about ZAP's API. A scan that did not reach an operation never passes.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

Declared = Mapping[str, set[int]]  # operation -> the 5xx it declares, never the 500
Answered = Mapping[str, Mapping[int, int]]  # operation -> how many answers of each status

THROTTLED = 429
# uvicorn's access log. The client matters: Compose's healthcheck calls from inside the container.
_LINE = re.compile(
    r'(?P<client>\S+):\d+ - "(?P<method>[A-Z]+) (?P<path>[^ ?]+)\S* .*?" (?P<status>\d{3})'
)


@dataclass(frozen=True)
class Alert:
    rule: str  # ZAP's plugin id
    name: str
    risk: str  # High, Medium, Low or Informational
    operation: str


@dataclass(frozen=True)
class Accepted:
    rule: str
    operation: str
    reason: str


def operations(schema: Mapping[str, Any]) -> dict[str, set[int]]:
    return {
        f"{method.upper()} {path}": {
            int(status) for status in operation["responses"] if status > "500"
        }
        for path, methods in schema["paths"].items()
        for method, operation in methods.items()
    }


def operation_of(method: str, path: str, known: Iterable[str]) -> str:
    """The declared operation a request belongs to, or the request itself."""
    for name in known:
        known_method, template = name.split(" ")
        pattern = re.sub(r"\\{\w+\\}", "[^/]+", re.escape(template))
        if method == known_method and re.fullmatch(pattern, path):
            return name
    return f"{method} {path}"


def answers(log: str, known: Iterable[str]) -> dict[str, dict[int, int]]:
    names = list(known)
    found: dict[str, dict[int, int]] = {}
    for match in _LINE.finditer(log):
        if match["client"] == "127.0.0.1":
            continue
        by_status = found.setdefault(operation_of(match["method"], match["path"], names), {})
        status = int(match["status"])
        by_status[status] = by_status.get(status, 0) + 1
    return found


def reasons(
    alerts: Iterable[Alert],
    answered: Answered,
    known: Declared,
    minimums: Mapping[str, int],
    accepted: Iterable[Accepted],
) -> list[str]:
    """Why this scan does not pass; empty when it does."""
    raised = {(a.rule, a.operation): a for a in alerts if a.risk != "Informational"}
    excused = {(a.rule, a.operation) for a in accepted}
    found = [
        f"{a.risk} alert {a.rule} on {a.operation}: {a.name}"
        for key, a in raised.items()
        if key not in excused
    ]
    found += [
        f"{rule} on {operation}: accepted but not found any more"
        for rule, operation in excused
        if (rule, operation) not in raised
    ]
    for operation, by_status in answered.items():
        found += [
            f"{operation}: answered {status}, {times} times"
            for status, times in by_status.items()
            if status >= 500 and status not in known.get(operation, ())
        ]
    for operation in known:
        by_status = answered.get(operation, {})
        # Neither a 429 nor a declared 503 says that the attack reached the code.
        past_limits = sum(n for s, n in by_status.items() if s != THROTTLED and s < 500)
        if not by_status:
            found.append(f"{operation}: never called")
        elif not any(200 <= status < 300 for status in by_status):
            found.append(f"{operation}: no 2xx answer")
        elif operation not in minimums:
            found.append(f"{operation}: no minimum defined")
        elif past_limits < minimums[operation]:
            found.append(
                f"{operation}: {past_limits} requests got past the limits, "
                f"at least {minimums[operation]} expected"
            )
    return found


def table(answered: Answered, known: Iterable[str], minimums: Mapping[str, int]) -> str:
    """The scan as a Markdown table, for the job summary."""
    lines = [
        "| Operation | Requests | 2xx | 4xx | 5xx | Throttled | Minimum |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for operation in known:
        by_status = answered.get(operation, {})
        throttled = by_status.get(THROTTLED, 0)
        of_class = {
            c: sum(n for status, n in by_status.items() if status // 100 == c) for c in (2, 4, 5)
        }
        lines.append(
            f"| `{operation}` | {sum(by_status.values())} | {of_class[2]} "
            f"| {of_class[4] - throttled} | {of_class[5]} | {throttled} "
            f"| {minimums.get(operation, 'none')} |"
        )
    return "\n".join(lines)
