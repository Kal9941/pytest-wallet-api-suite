"""Test doubles that are not mocks: a clock the test moves by hand, an antifraud that answers
with the contract."""

import json
from datetime import datetime, timedelta
from typing import Any

from tests.contract.answers import APPROVED
from wallet.clients.antifraud import Assessment, TransferFacts, parse_assessment


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self._now = start

    def now(self) -> datetime:
        return self._now

    def set(self, instant: datetime) -> None:
        self._now = instant

    def advance(self, **delta: float) -> None:
        self._now += timedelta(**delta)


class FakeAntifraud:
    """Approves until told otherwise. ``answer`` is a body of the contract, read by the real
    parser, or the error to raise."""

    def __init__(self) -> None:
        self.calls: list[TransferFacts] = []
        self.answer: dict[str, Any] | Exception = APPROVED

    async def assess(self, facts: TransferFacts) -> Assessment:
        self.calls.append(facts)
        if isinstance(self.answer, Exception):
            raise self.answer
        return parse_assessment(json.dumps(self.answer).encode())
