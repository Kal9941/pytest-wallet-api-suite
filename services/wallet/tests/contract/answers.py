"""The antifraud answers the wallet relies on.

The Pact consumer test puts exactly these objects in the contract and ``FakeAntifraud``
answers with them, so the fake cannot say anything the real provider is not verified for.
"""

from typing import Any

APPROVED: dict[str, Any] = {"decision": "approved", "reasons": []}
DENIED_NEW_ACCOUNT: dict[str, Any] = {
    "decision": "denied",
    "reasons": ["new_account_high_amount"],
}
DENIED_FIRST_TRANSFER: dict[str, Any] = {
    "decision": "denied",
    "reasons": ["first_transfer_high_amount"],
}
