"""The p95 limit of each route, and the fewest requests that make its p95 worth reading.

Rule: the highest p95 of five runs on GitHub's hosted runner, times 2, rounded up to the next
10 ms. The margin is for the noise of shared machines. A limit changes only with five new
measurements, never to make a red run green.

p95 in ms, 2026-12-24, commit 913cba6:

    login      410  340  290  310  300
    balance     61   46   52   56   53
    statement   48   44   30   30   24
    deposit    210   57   59   86   86
    transfer   230  140  100  130  100
    quote      210   73   78  100   86
    convert    130   92  100  140  120
"""

from gate import Limit

LIMITS = {
    "login": Limit(p95_ms=820, min_requests=145),
    "balance": Limit(p95_ms=130, min_requests=300),
    "statement": Limit(p95_ms=100, min_requests=300),
    "deposit": Limit(p95_ms=420, min_requests=140),
    "transfer": Limit(p95_ms=460, min_requests=290),
    "quote": Limit(p95_ms=420, min_requests=100),
    "convert": Limit(p95_ms=280, min_requests=100),
}
