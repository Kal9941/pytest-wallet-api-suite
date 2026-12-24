"""Reading PostgreSQL error codes out of driver exceptions."""

FOREIGN_KEY_VIOLATION = "23503"
UNIQUE_VIOLATION = "23505"


def sqlstate(exc: BaseException) -> str | None:
    """The SQLSTATE behind a SQLAlchemy error (asyncpg keeps it on ``orig`` or its cause)."""
    orig = getattr(exc, "orig", None)
    cause = getattr(orig, "__cause__", None)
    return getattr(orig, "sqlstate", None) or getattr(cause, "sqlstate", None)
