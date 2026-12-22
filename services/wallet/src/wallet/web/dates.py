"""Date text in São Paulo time. Month names are ours: the server's locale does not matter."""

from datetime import datetime

from wallet.core.clock import SAO_PAULO

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _day(local: datetime, *, year: bool) -> str:
    text = f"{local.day} {_MONTHS[local.month - 1]}"
    return f"{text} {local.year}" if year else text


def format_when(instant: datetime, now: datetime) -> str:
    local, today = instant.astimezone(SAO_PAULO), now.astimezone(SAO_PAULO).date()
    age = (today - local.date()).days
    names = {0: "Today", 1: "Yesterday"}
    day = names.get(age) or _day(local, year=local.year != today.year)
    return f"{day}, {local:%H:%M}"


def format_instant(instant: datetime) -> str:
    local = instant.astimezone(SAO_PAULO)
    return f"{_day(local, year=True)}, {local:%H:%M}"
