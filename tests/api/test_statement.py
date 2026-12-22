import base64
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.factories import bearer, deposit, transfer, user

pytestmark = pytest.mark.api


async def _page(client: AsyncClient, token: str, **params: Any) -> dict[str, Any]:
    r = await client.get("/v1/wallet/statement", params=params, headers=bearer(token))
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


async def _all_ids(client: AsyncClient, token: str, first: dict[str, Any]) -> list[str]:
    seen = [e["id"] for e in first["items"]]
    cursor = first["next_cursor"]
    while cursor:
        page = await _page(client, token, limit=10, cursor=cursor)
        seen += [e["id"] for e in page["items"]]
        cursor = page["next_cursor"]
    return seen


async def test_statement_lists_newest_first_with_counterparty(client: AsyncClient) -> None:
    a = await user(client)
    b = await user(client, name="Bia", email="bia@example.com")
    await deposit(client, a.token, 1_000)
    await transfer(client, a.token, "bia@example.com", 300, "lunch")
    items = (await _page(client, a.token))["items"]
    assert [(e["type"], e["amount_cents"]) for e in items] == [
        ("transfer_out", -300),
        ("deposit", 1_000),
    ]
    assert items[0]["counterparty"] == {"name": "Bia", "masked_email": "b***@example.com"}
    assert items[0]["description"] == "lunch"
    assert items[1]["counterparty"] is None
    received = (await _page(client, b.token))["items"]
    assert received[0]["type"] == "transfer_in"
    assert received[0]["counterparty"]["name"] == "Kal"


async def test_statement_defaults_to_20_items(client: AsyncClient) -> None:
    u = await user(client)
    for _ in range(21):
        await deposit(client, u.token, 100)
    page = await _page(client, u.token)
    assert len(page["items"]) == 20
    assert page["next_cursor"]


async def test_statement_pages_cover_everything_once(client: AsyncClient) -> None:
    u = await user(client)
    for i in range(25):
        await deposit(client, u.token, 100 + i)
    first = await _page(client, u.token, limit=10)
    assert len(first["items"]) == 10
    seen = await _all_ids(client, u.token, first)
    assert len(seen) == len(set(seen)) == 25


async def test_statement_last_page_has_no_cursor_when_exact(client: AsyncClient) -> None:
    u = await user(client)
    for _ in range(10):
        await deposit(client, u.token, 100)
    page = await _page(client, u.token, limit=10)
    assert len(page["items"]) == 10
    assert page["next_cursor"] is None


async def test_statement_is_stable_under_inserts(client: AsyncClient) -> None:
    u = await user(client)
    for i in range(25):
        await deposit(client, u.token, 100 + i)
    first = await _page(client, u.token, limit=10)
    for _ in range(3):
        await deposit(client, u.token, 999)
    seen = await _all_ids(client, u.token, first)
    assert len(seen) == len(set(seen)) == 25
    assert all(e["amount_cents"] != 999 for e in first["items"])


async def test_empty_statement(client: AsyncClient) -> None:
    u = await user(client)
    assert await _page(client, u.token) == {"items": [], "next_cursor": None}


@pytest.mark.parametrize("limit", [0, 101, "x"])
async def test_statement_rejects_limit_out_of_range(client: AsyncClient, limit: Any) -> None:
    u = await user(client)
    r = await client.get("/v1/wallet/statement", params={"limit": limit}, headers=bearer(u.token))
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


@pytest.mark.parametrize("limit", [1, 100])
async def test_statement_accepts_limit_bounds(client: AsyncClient, limit: int) -> None:
    u = await user(client)
    await deposit(client, u.token, 100)
    await deposit(client, u.token, 100)
    page = await _page(client, u.token, limit=limit)
    assert len(page["items"]) == min(limit, 2)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode()


@pytest.mark.parametrize(
    "cursor",
    [
        "abc",
        "!!!",
        _b64(b"junk"),
        _b64(b"not-a-date|" + str(uuid4()).encode()),
        _b64(b"9999-12-31T23:59:59-05:00|" + str(uuid4()).encode()),
    ],
)
async def test_statement_rejects_garbage_cursor(client: AsyncClient, cursor: str) -> None:
    u = await user(client)
    r = await client.get("/v1/wallet/statement", params={"cursor": cursor}, headers=bearer(u.token))
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_cursor"


async def test_statement_never_shows_other_users_entries(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 100)
    assert (await _page(client, b.token))["items"] == []


async def test_statement_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/v1/wallet/statement")
    assert r.status_code == 401


async def test_statement_rejects_overlong_cursor_as_invalid_cursor(client: AsyncClient) -> None:
    u = await user(client)
    r = await client.get(
        "/v1/wallet/statement", params={"cursor": "A" * 201}, headers=bearer(u.token)
    )
    assert r.status_code == 422
    assert r.json()["code"] == "invalid_cursor"


async def test_entries_carry_the_transfer_id(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    sent = (await transfer(client, a.token, b.email, 300)).json()
    outgoing, deposited = (await _page(client, a.token))["items"]
    (incoming,) = (await _page(client, b.token))["items"]
    assert outgoing["transfer_id"] == incoming["transfer_id"] == sent["id"]
    assert deposited["transfer_id"] is None
