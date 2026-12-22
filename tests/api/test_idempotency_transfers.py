from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.factories import balance, bearer, deposit, transfer, user
from tests.fakes import FakeClock
from wallet.services import idempotency
from wallet.services.idempotency import Reservation

pytestmark = pytest.mark.api

REPLAYED = "Idempotent-Replayed"


async def test_transfer_replay_moves_money_once(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    r1 = await transfer(client, a.token, b.email, 300, key="transfer-key-1")
    r2 = await transfer(client, a.token, b.email, 300, key="transfer-key-1")
    assert (r1.status_code, r2.status_code) == (201, 201)
    assert r2.json() == r1.json()
    assert r2.content == r1.content
    assert REPLAYED not in r1.headers
    assert r2.headers[REPLAYED] == "true"
    assert await balance(client, a.token) == 700
    assert await balance(client, b.token) == 300


async def test_transfer_same_key_other_body_is_rejected(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    await transfer(client, a.token, b.email, 300, key="transfer-key-1")
    r = await transfer(client, a.token, b.email, 301, key="transfer-key-1")
    assert r.status_code == 422
    assert r.json()["code"] == "idempotency_key_reused"
    assert await balance(client, a.token) == 700


async def test_same_key_on_the_other_route_is_rejected(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000, key="shared-route-key")
    r = await transfer(client, a.token, b.email, 100, key="shared-route-key")
    assert r.status_code == 422
    assert r.json()["code"] == "idempotency_key_reused"
    assert await balance(client, b.token) == 0


async def test_refused_transfer_replays_the_refusal(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    r1 = await transfer(client, a.token, b.email, 100, key="refused-key-1")
    assert r1.status_code == 422
    assert r1.json()["code"] == "insufficient_funds"
    await deposit(client, a.token, 500)
    r2 = await transfer(client, a.token, b.email, 100, key="refused-key-1")
    assert r2.status_code == 422
    assert r2.json() == r1.json()
    assert r2.headers["content-type"].startswith("application/problem+json")
    assert r2.headers[REPLAYED] == "true"
    assert await balance(client, a.token) == 500


async def test_transfer_requires_an_idempotency_key(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 500)
    r = await client.post(
        "/v1/transfers", json={"to_key": b.email, "amount_cents": 1}, headers=bearer(a.token)
    )
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert await balance(client, a.token) == 500


async def test_refusal_is_returned_even_if_storing_it_fails(
    client: AsyncClient, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_complete = idempotency.complete

    async def flaky_complete(
        session: AsyncSession, reservation: Reservation, status: int, body: dict[str, Any]
    ) -> bool:
        if status >= 400:
            raise RuntimeError("database hiccup while storing the refusal")
        return await real_complete(session, reservation, status, body)

    monkeypatch.setattr(idempotency, "complete", flaky_complete)
    a, b = await user(client), await user(client)
    r1 = await transfer(client, a.token, b.email, 100, key="flaky-key-1")
    assert r1.status_code == 422
    assert r1.json()["code"] == "insufficient_funds"
    r2 = await transfer(client, a.token, b.email, 100, key="flaky-key-1")
    assert r2.status_code == 409  # still processing until the lease expires
    clock.advance(seconds=31)
    await deposit(client, a.token, 500)
    r3 = await transfer(client, a.token, b.email, 100, key="flaky-key-1")
    assert r3.status_code == 201
    assert REPLAYED not in r3.headers


async def test_refusal_replay_is_byte_identical(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    r1 = await transfer(client, a.token, b.email, 100, key="bytes-key-2")
    r2 = await transfer(client, a.token, b.email, 100, key="bytes-key-2")
    assert r1.status_code == 422
    assert r2.headers[REPLAYED] == "true"
    assert r2.content == r1.content
