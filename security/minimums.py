"""The fewest requests of each operation that make its scan worth something.

Rule: the requests of a run on GitHub's hosted runner, halved and rounded down. The counts hardly
move between runs: ZAP sends the same attacks to the same requests. A minimum changes only when
the smoke or the rules change, never to make a red run green.

Measured on 2026-12-24, commit fe39008:

    GET /health                          15
    POST /v1/auth/signup                622
    POST /v1/auth/login                 441
    POST /v1/auth/refresh               226
    POST /v1/auth/logout                226
    GET /v1/me                           19
    GET /v1/wallet                       28
    POST /v1/wallet/deposits            236
    GET /v1/keys/{key}                  355
    POST /v1/transfers                 1051
    GET /v1/transfers/{transfer_id}     357
    GET /v1/wallet/statement           1103
    POST /v1/quotes                     637
    POST /v1/conversions                222
"""

MINIMUMS = {
    "GET /health": 7,
    "POST /v1/auth/signup": 311,
    "POST /v1/auth/login": 220,
    "POST /v1/auth/refresh": 113,
    "POST /v1/auth/logout": 113,
    "GET /v1/me": 9,
    "GET /v1/wallet": 14,
    "POST /v1/wallet/deposits": 118,
    "GET /v1/keys/{key}": 177,
    "POST /v1/transfers": 525,
    "GET /v1/transfers/{transfer_id}": 178,
    "GET /v1/wallet/statement": 551,
    "POST /v1/quotes": 318,
    "POST /v1/conversions": 111,
}
