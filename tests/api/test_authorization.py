"""BOLA: nobody reaches another user's data by swapping an id or a key.

Wallet and statement take no id at all; their isolation is covered in test_statement.py.
"""

from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import balance, bearer, deposit, idem, transfer, user

pytestmark = pytest.mark.api


async def test_receiver_opens_the_receipt_from_the_statement(client: AsyncClient) -> None:
    a, b = await user(client, name="Ana"), await user(client, name="Bia")
    await deposit(client, a.token, 1_000)
    await transfer(client, a.token, b.email, 300)
    statement = (await client.get("/v1/wallet/statement", headers=bearer(b.token))).json()
    path = f"/v1/transfers/{statement['items'][0]['transfer_id']}"
    received = await client.get(path, headers=bearer(b.token))
    sent = await client.get(path, headers=bearer(a.token))
    assert (received.status_code, sent.status_code) == (200, 200)
    assert received.json() == {**sent.json(), "direction": "received"}
    assert sent.json()["direction"] == "sent"


async def test_other_users_receipt_looks_like_a_missing_one(client: AsyncClient) -> None:
    a, b, c = await user(client), await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    sent = (await transfer(client, a.token, b.email, 300)).json()
    theirs = await client.get(f"/v1/transfers/{sent['id']}", headers=bearer(c.token))
    missing = await client.get(f"/v1/transfers/{uuid4()}", headers=bearer(c.token))
    assert theirs.status_code == missing.status_code == 404
    assert theirs.json()["code"] == "transfer_not_found"
    assert theirs.content == missing.content


async def test_receipt_requires_a_token(client: AsyncClient) -> None:
    r = await client.get(f"/v1/transfers/{uuid4()}")
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"


async def test_deleted_user_cannot_read_a_receipt(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    gone = await user(client)
    async with owner_engine.begin() as c:
        await c.execute(text("DELETE FROM users WHERE id = :id"), {"id": gone.id})
    r = await client.get(f"/v1/transfers/{uuid4()}", headers=bearer(gone.token))
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"


async def test_receipts_are_visible_only_to_their_parties(client: AsyncClient) -> None:
    users = {name: await user(client, name=name) for name in ("A", "B", "C")}
    for u in users.values():
        await deposit(client, u.token, 1_000)
    sent = {}
    for pair in ("AB", "BC", "CA", "AC"):
        r = await transfer(client, users[pair[0]].token, users[pair[1]].email, 100)
        assert r.status_code == 201, r.text
        sent[pair] = r.json()["id"]
    for pair, transfer_id in sent.items():
        for name, u in users.items():
            r = await client.get(f"/v1/transfers/{transfer_id}", headers=bearer(u.token))
            if name in pair:
                assert r.status_code == 200, (pair, name)
                assert r.json()["direction"] == ("sent" if name == pair[0] else "received")
            else:
                assert r.status_code == 404, (pair, name)
                assert r.json()["code"] == "transfer_not_found"


async def test_another_users_key_never_replays_my_answer(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    answers = [
        await client.post(
            "/v1/wallet/deposits",
            json={"amount_cents": amount},
            headers={**bearer(u.token), **idem("shared-key-1")},
        )
        for u, amount in ((a, 1_000), (b, 2_000))
    ]
    assert [r.status_code for r in answers] == [201, 201]
    assert all("Idempotent-Replayed" not in r.headers for r in answers)
    assert answers[0].json()["entry_id"] != answers[1].json()["entry_id"]
    assert await balance(client, a.token) == 1_000
    assert await balance(client, b.token) == 2_000
