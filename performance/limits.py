"""The p95 limit of each route, and the fewest requests that make its p95 worth reading."""

from gate import Limit

LIMITS = {
    "login": Limit(p95_ms=1, min_requests=145),
    "balance": Limit(p95_ms=1, min_requests=300),
    "statement": Limit(p95_ms=1, min_requests=300),
    "deposit": Limit(p95_ms=1, min_requests=55),
    "transfer": Limit(p95_ms=1, min_requests=290),
}
