from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import balance, bearer, deposit, idem, transfer, user

pytestmark = pytest.mark.api


async def test_transfer_moves_money_between_wallets(client: AsyncClient) -> None:
    a = await user(client)
    b = await user(client, name="Bia", email="bia@example.com")
    await deposit(client, a.token, 1_000)
    r = await transfer(client, a.token, "bia@example.com", 300, "lunch")
    assert r.status_code == 201
    body = r.json()
    assert body["balance_cents"] == 700
    assert body["amount_cents"] == 300
    assert body["status"] == "completed"
    assert body["to"] == {"name": "Bia", "masked_email": "b***@example.com"}
    assert body["id"] and body["created_at"]
    assert await balance(client, b.token) == 300


async def test_transfer_by_alias_variant(client: AsyncClient) -> None:
    a = await user(client)
    b = await user(client, alias="bia.s")
    await deposit(client, a.token, 1_000)
    assert (await transfer(client, a.token, " BIA.S ", 1)).status_code == 201
    assert await balance(client, b.token) == 1


async def test_transfer_of_the_exact_balance_leaves_zero(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 500)
    r = await transfer(client, a.token, b.email, 500)
    assert r.status_code == 201
    assert r.json()["balance_cents"] == 0


async def test_transfer_one_cent_above_balance_is_refused(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 500)
    r = await transfer(client, a.token, b.email, 501)
    assert r.status_code == 422
    assert r.json()["code"] == "insufficient_funds"
    assert await balance(client, a.token) == 500
    assert await balance(client, b.token) == 0
    async with owner_engine.connect() as c:
        assert (await c.execute(text("SELECT count(*) FROM transfers"))).scalar_one() == 0
        entries = (await c.execute(text("SELECT count(*) FROM ledger_entries"))).scalar_one()
    assert entries == 1  # only the deposit


@pytest.mark.parametrize("own_key", ["email", "alias"])
async def test_transfer_to_own_key_is_refused(client: AsyncClient, own_key: str) -> None:
    a = await user(client, alias="kal.self")
    await deposit(client, a.token, 500)
    key = a.email.upper() if own_key == "email" else "KAL.SELF"
    r = await transfer(client, a.token, key, 100)
    assert r.status_code == 422
    assert r.json()["code"] == "self_transfer"
    assert await balance(client, a.token) == 500


async def test_transfer_to_unknown_key_is_404(client: AsyncClient) -> None:
    a = await user(client)
    await deposit(client, a.token, 500)
    r = await transfer(client, a.token, "ghost@example.com", 100)
    assert r.status_code == 404
    assert r.json()["code"] == "key_not_found"
    assert await balance(client, a.token) == 500


@pytest.mark.parametrize(
    "amount", [0, -1, 10.5, 100.0, "100", True, None, 9_223_372_036_854_775_808]
)
async def test_transfer_rejects_invalid_amounts(client: AsyncClient, amount: Any) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 500)
    r = await transfer(client, a.token, b.email, amount)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert await balance(client, a.token) == 500


async def test_transfer_of_bigint_max_is_insufficient_funds_not_a_crash(
    client: AsyncClient,
) -> None:
    a, b = await user(client), await user(client)
    r = await transfer(client, a.token, b.email, 9_223_372_036_854_775_807)
    assert r.status_code == 422
    assert r.json()["code"] == "insufficient_funds"


@pytest.mark.parametrize(("length", "status"), [(140, 201), (141, 422)])
async def test_transfer_description_max_140(client: AsyncClient, length: int, status: int) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 500)
    r = await transfer(client, a.token, b.email, 1, "x" * length)
    assert r.status_code == status


async def test_transfer_requires_auth(client: AsyncClient) -> None:
    r = await client.post(
        "/v1/transfers", json={"to_key": "a@b.com", "amount_cents": 1}, headers=idem()
    )
    assert r.status_code == 401


@pytest.mark.parametrize(
    ("to_key", "description"), [("bi\x00a@example.com", None), (None, "lun\x00ch")]
)
async def test_transfer_rejects_nul_characters(
    client: AsyncClient, to_key: str | None, description: str | None
) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 500)
    r = await transfer(client, a.token, to_key or b.email, 1, description)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert await balance(client, a.token) == 500


async def test_transfer_accepts_an_explicit_null_description(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 500)
    r = await client.post(
        "/v1/transfers",
        json={"to_key": b.email, "amount_cents": 1, "description": None},
        headers={**bearer(a.token), **idem()},
    )
    assert r.status_code == 201
