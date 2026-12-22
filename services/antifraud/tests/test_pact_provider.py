"""Provider side of the contract: replays what the wallet expects against the real service.

The pact file is written by the wallet's consumer test, which must run first. Without it this
test fails: a contract that was not checked is not a contract that holds.
"""

import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn
from pact import Verifier

from antifraud.main import create_app

pytestmark = pytest.mark.contract

PACT_FILE = Path(__file__).resolve().parents[3] / "pacts" / "wallet-antifraud.json"


@pytest.fixture
def service_url() -> Iterator[str]:
    server = uvicorn.Server(
        uvicorn.Config(create_app(), host="127.0.0.1", port=0, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    give_up = time.monotonic() + 10
    while not server.started:
        assert thread.is_alive() and time.monotonic() < give_up, "the service did not start"
        time.sleep(0.02)
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(timeout=10)


def test_antifraud_honors_the_wallet_contract(service_url: str) -> None:
    assert PACT_FILE.is_file(), "no pact file: run the wallet's tests/contract first"
    # The verifier is happy with an empty contract, so count what it is about to check.
    assert len(json.loads(PACT_FILE.read_text(encoding="utf-8"))["interactions"]) == 4
    verifier = Verifier("antifraud", host="127.0.0.1").add_transport(url=service_url)
    verifier.add_source(PACT_FILE).verify()
