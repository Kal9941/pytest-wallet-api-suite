from typing import Any

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.api

VALID: dict[str, Any] = {
    "amount_cents": 100,
    "account_age_seconds": 0,
    "first_transfer_to_recipient": True,
}


async def test_approves(client: AsyncClient) -> None:
    r = await client.post("/v1/assessments", json=VALID)
    assert r.status_code == 200
    assert r.json() == {"decision": "approved", "reasons": []}


async def test_denies_with_the_reason(client: AsyncClient) -> None:
    r = await client.post("/v1/assessments", json={**VALID, "amount_cents": 100_001})
    assert r.status_code == 200
    assert r.json() == {"decision": "denied", "reasons": ["new_account_high_amount"]}


async def test_the_largest_wallet_amount_gets_a_decision(client: AsyncClient) -> None:
    """The wallet accepts up to 2^63-1: a 422 here would look like an outage there."""
    r = await client.post("/v1/assessments", json={**VALID, "amount_cents": 2**63 - 1})
    assert r.status_code == 200
    assert r.json()["decision"] == "denied"


@pytest.mark.parametrize(
    "body",
    [
        {**VALID, "amount_cents": 0},
        {**VALID, "amount_cents": 10.5},
        {**VALID, "amount_cents": "100"},
        {**VALID, "amount_cents": True},
        {**VALID, "account_age_seconds": -1},
        {**VALID, "first_transfer_to_recipient": "yes"},
        {**VALID, "first_transfer_to_recipient": 1},
        {**VALID, "email": "someone@example.com"},
        *({k: v for k, v in VALID.items() if k != missing} for missing in VALID),
    ],
)
async def test_invalid_requests_are_422(client: AsyncClient, body: dict[str, Any]) -> None:
    r = await client.post("/v1/assessments", json=body)
    assert r.status_code == 422
    assert r.headers["content-type"] == "application/problem+json"
    problem = r.json()
    assert (problem["status"], problem["code"]) == (422, "validation_error")
    assert problem["errors"]
    assert "someone@example.com" not in r.text


async def test_health(client: AsyncClient) -> None:
    r = await client.get("/health")
    assert (r.status_code, r.json()) == (200, {"status": "ok"})
