import base64
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from wallet.core.cursor import Cursor, InvalidCursorError, decode_cursor, encode_cursor

pytestmark = pytest.mark.unit


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode()


def test_cursor_round_trip_keeps_microseconds_and_tz() -> None:
    c = Cursor(datetime(2026, 12, 21, 10, 0, 0, 123456, tzinfo=UTC), uuid4())
    assert decode_cursor(encode_cursor(c)) == c


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "abc",
        "!!!",
        _b64(b"junk"),
        _b64(b"not-a-date|" + str(uuid4()).encode()),
        _b64(b"2026-12-21T10:00:00+00:00|not-a-uuid"),
        _b64(b"2026-12-21T10:00:00|" + str(uuid4()).encode()),  # naive datetime
        _b64(b"\xff\xfe"),
        _b64(b"9999-12-31T23:59:59-05:00|" + str(uuid4()).encode()),  # overflows UTC
        _b64(b"0001-01-01T00:00:00+05:00|" + str(uuid4()).encode()),  # underflows UTC
    ],
)
def test_decode_cursor_rejects_garbage(raw: str) -> None:
    with pytest.raises(InvalidCursorError):
        decode_cursor(raw)
