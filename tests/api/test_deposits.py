from typing import Any

import pytest
from httpx import AsyncClient

from tests.factories import balance, bearer, deposit, idem, user

pytestmark = pytest.mark.api


@pytest.mark.parametrize("amount", [100, 1_000_000])
async def test_deposit_accepts_the_bounds(client: AsyncClient, amount: int) -> None:
    u = await user(client)
    body = await deposit(client, u.token, amount)
    assert body["balance_cents"] == amount
    assert body["entry_id"]
    assert await balance(client, u.token) == amount


@pytest.mark.parametrize("amount", [99, 1_000_001, 0, -100])
async def test_deposit_rejects_out_of_bounds(client: AsyncClient, amount: int) -> None:
    u = await user(client)
    r = await client.post(
        "/v1/wallet/deposits",
        json={"amount_cents": amount},
        headers={**bearer(u.token), **idem()},
    )
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert await balance(client, u.token) == 0


@pytest.mark.parametrize("amount", [10.5, 100.0, "100", True, None])
async def test_deposit_rejects_non_integer_amounts(client: AsyncClient, amount: Any) -> None:
    u = await user(client)
    r = await client.post(
        "/v1/wallet/deposits",
        json={"amount_cents": amount},
        headers={**bearer(u.token), **idem()},
    )
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert await balance(client, u.token) == 0


async def test_deposits_accumulate(client: AsyncClient) -> None:
    u = await user(client)
    await deposit(client, u.token, 100)
    body = await deposit(client, u.token, 250)
    assert body["balance_cents"] == 350


async def test_deposit_requires_auth(client: AsyncClient) -> None:
    r = await client.post("/v1/wallet/deposits", json={"amount_cents": 100}, headers=idem())
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"


async def test_wallet_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/v1/wallet")
    assert r.status_code == 401
