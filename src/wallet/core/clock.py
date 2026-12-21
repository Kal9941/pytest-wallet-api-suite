"""Time source. Injected so tests can pin "now" (leases, key expiry, business days)."""

from datetime import UTC, date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


def business_date(instant: datetime) -> date:
    """The calendar day in São Paulo, where the daily limit resets at midnight."""
    return instant.astimezone(SAO_PAULO).date()
