"""Test data builders that go through the public API."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from httpx import AsyncClient, Response

PASSWORD = "correct horse"


def unique_email() -> str:
    return f"user-{uuid4().hex[:8]}@example.com"


async def signup(
    client: AsyncClient,
    *,
    name: str = "Kal",
    email: str | None = None,
    password: str = PASSWORD,
    alias: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"name": name, "email": email or unique_email(), "password": password}
    if alias is not None:
        body["alias"] = alias
    r = await client.post("/v1/auth/signup", json=body)
    assert r.status_code == 201, r.text
    data: dict[str, Any] = r.json()
    return data


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    r = await client.post("/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def idem(key: str | None = None) -> dict[str, str]:
    """Idempotency-Key header; a fresh key unless one is given."""
    return {"Idempotency-Key": key or uuid4().hex}


async def user(
    client: AsyncClient,
    *,
    name: str = "Kal",
    email: str | None = None,
    alias: str | None = None,
) -> SimpleNamespace:
    """Signed-up and logged-in user: ``id``, ``email``, ``alias``, ``token``."""
    created = await signup(client, name=name, email=email, alias=alias)
    tokens = await login(client, created["email"])
    return SimpleNamespace(
        id=created["id"], email=created["email"], alias=alias, token=tokens["access_token"]
    )


async def deposit(
    client: AsyncClient,
    token: str,
    amount_cents: int,
    *,
    key: str | None = None,
    currency: str | None = None,
) -> dict[str, Any]:
    body = {"amount_cents": amount_cents} | ({"currency": currency} if currency else {})
    r = await client.post(
        "/v1/wallet/deposits",
        json=body,
        headers={**bearer(token), **idem(key)},
    )
    assert r.status_code == 201, r.text
    data: dict[str, Any] = r.json()
    return data


async def balance(client: AsyncClient, token: str) -> int:
    r = await client.get("/v1/wallet", headers=bearer(token))
    assert r.status_code == 200, r.text
    value: int = r.json()["balance_cents"]
    return value


async def balances(client: AsyncClient, token: str) -> dict[str, int]:
    r = await client.get("/v1/wallet", headers=bearer(token))
    assert r.status_code == 200, r.text
    return {b["currency"]: b["balance_cents"] for b in r.json()["balances"]}


async def transfer(
    client: AsyncClient,
    token: str,
    to_key: str,
    amount_cents: Any,
    description: str | None = None,
    *,
    key: str | None = None,
    currency: str | None = None,
) -> Response:
    body: dict[str, Any] = {"to_key": to_key, "amount_cents": amount_cents}
    if description is not None:
        body["description"] = description
    if currency is not None:
        body["currency"] = currency
    return await client.post("/v1/transfers", json=body, headers={**bearer(token), **idem(key)})


async def quote(
    client: AsyncClient, token: str, amount_cents: Any, pair: tuple[str, str] = ("BRL", "USD")
) -> Response:
    body = {"from_currency": pair[0], "to_currency": pair[1], "amount_cents": amount_cents}
    return await client.post("/v1/quotes", json=body, headers=bearer(token))


async def convert(
    client: AsyncClient, token: str, quote_id: str, *, key: str | None = None
) -> Response:
    headers = {**bearer(token), **idem(key)}
    return await client.post("/v1/conversions", json={"quote_id": quote_id}, headers=headers)
