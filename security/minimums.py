"""The fewest requests of each operation that make its scan worth something."""

MINIMUMS = dict.fromkeys(
    (
        "GET /health",
        "POST /v1/auth/signup",
        "POST /v1/auth/login",
        "POST /v1/auth/refresh",
        "POST /v1/auth/logout",
        "GET /v1/me",
        "GET /v1/wallet",
        "POST /v1/wallet/deposits",
        "GET /v1/wallet/statement",
        "GET /v1/keys/{key}",
        "POST /v1/transfers",
        "GET /v1/transfers/{transfer_id}",
        "POST /v1/quotes",
        "POST /v1/conversions",
    ),
    1,
)
