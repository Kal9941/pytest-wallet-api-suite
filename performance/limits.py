"""The p95 limit of each route, and the fewest requests that make its p95 worth reading."""

from gate import Limit

LIMITS = {
    "login": Limit(p95_ms=1, min_requests=1),
    "balance": Limit(p95_ms=1, min_requests=1),
    "statement": Limit(p95_ms=1, min_requests=1),
    "deposit": Limit(p95_ms=1, min_requests=1),
    "transfer": Limit(p95_ms=1, min_requests=1),
}
