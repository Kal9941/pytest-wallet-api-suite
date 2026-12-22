"""Consumer side of the contract: what the wallet sends to the antifraud service and the
answers it relies on. A green run writes ``pacts/wallet-antifraud.json``, which the antifraud
suite replays against the real service."""

from dataclasses import asdict
from pathlib import Path
from typing import Any

import pytest
from pact import Pact

from tests.contract.answers import APPROVED, DENIED_FIRST_TRANSFER, DENIED_NEW_ACCOUNT
from wallet.clients.antifraud import HttpAntifraud, TransferFacts

pytestmark = pytest.mark.contract

PACTS = Path(__file__).resolve().parents[4] / "pacts"
PACT_FILE = PACTS / "wallet-antifraud.json"

INTERACTIONS: list[tuple[str, TransferFacts, dict[str, Any]]] = [
    ("the highest transfer from a new account", TransferFacts(100_000, 0, True), APPROVED),
    (
        "a high amount from a new account",
        TransferFacts(100_001, 86_399, False),
        DENIED_NEW_ACCOUNT,
    ),
    ("the highest first transfer allowed", TransferFacts(300_000, 86_400, True), APPROVED),
    (
        "a high first transfer to a recipient",
        TransferFacts(300_001, 86_400, True),
        DENIED_FIRST_TRANSFER,
    ),
]


async def test_wallet_contract_with_antifraud() -> None:
    PACT_FILE.unlink(missing_ok=True)  # a failed run must not leave an old contract behind
    pact = Pact("wallet", "antifraud").with_specification("V4")
    for name, facts, answer in INTERACTIONS:
        (
            pact.upon_receiving(name)
            .with_request("POST", "/v1/assessments")
            .with_body(asdict(facts), content_type="application/json")
            .will_respond_with(200)
            .with_body(answer, content_type="application/json")
        )

    with pact.serve() as server:  # leaving the block fails if any interaction was not used
        client = HttpAntifraud(str(server.url), timeout_seconds=5)
        try:
            for name, facts, answer in INTERACTIONS:
                assessment = await client.assess(facts)
                assert assessment.approved == (answer["decision"] == "approved"), name
                assert list(assessment.reasons) == answer["reasons"], name
        finally:
            await client.aclose()

    PACTS.mkdir(exist_ok=True)
    pact.write_file(PACTS, overwrite=True)
    assert PACT_FILE.is_file()
