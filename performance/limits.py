"""The p95 limit of each route, and the fewest requests that make its p95 worth reading.

Rule: the highest p95 of five runs on GitHub's hosted runner, times 2, rounded up to the next
10 ms. The margin is for the noise of shared machines. A limit changes only with five new
measurements, never to make a red run green.

p95 in ms, 2026-12-23, commit 95f7ed7:

    balance     33   31   23   37   26
    login      350  340  270  340  320
    statement   28   32   21   33   25
    deposit     51   48   30   65   76
    transfer   100  130   73  110  190
"""

from gate import Limit

LIMITS = {
    "login": Limit(p95_ms=700, min_requests=145),
    "balance": Limit(p95_ms=80, min_requests=300),
    "statement": Limit(p95_ms=70, min_requests=300),
    "deposit": Limit(p95_ms=160, min_requests=140),
    "transfer": Limit(p95_ms=380, min_requests=290),
    "quote": Limit(p95_ms=1000, min_requests=100),
    "convert": Limit(p95_ms=1000, min_requests=100),
}
