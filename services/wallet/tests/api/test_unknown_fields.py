"""A body field that does not exist is refused: ignoring it hides a mistake of the client."""

from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from tests.factories import PASSWORD, balances, bearer, deposit, idem, unique_email, user

pytestmark = pytest.mark.api

# One valid body for each operation that takes one.
BODIES: dict[str, dict[str, Any]] = {
    "/v1/auth/signup": {"name": "Kal", "email": "new@example.com", "password": PASSWORD},
    "/v1/auth/login": {"email": "kal@example.com", "password": PASSWORD},
    "/v1/auth/refresh": {"refresh_token": "a-token"},
    "/v1/auth/logout": {"refresh_token": "a-token"},
    "/v1/wallet/deposits": {"amount_cents": 1_000},
    "/v1/transfers": {"to_key": "bia@example.com", "amount_cents": 100},
    "/v1/quotes": {"from_currency": "BRL", "to_currency": "USD", "amount_cents": 1_000},
    "/v1/conversions": {"quote_id": str(uuid4())},
}


def test_every_body_is_declared_closed(app: FastAPI) -> None:
    """Read from OpenAPI, so that a new route cannot stay out of this file."""
    schema = app.openapi()
    closed = {}
    for path, methods in schema["paths"].items():
        for operation in methods.values():
            if path.startswith("/v1/") and "requestBody" in operation:
                ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
                model = schema["components"]["schemas"][ref.rsplit("/", 1)[1]]
                closed[path] = model.get("additionalProperties")
    assert closed == dict.fromkeys(BODIES, False)


@pytest.mark.parametrize("path", BODIES)
async def test_an_unknown_field_is_refused_by_name(client: AsyncClient, path: str) -> None:
    token = (await user(client)).token
    r = await client.post(
        path, json=BODIES[path] | {"is_admin": True}, headers={**bearer(token), **idem()}
    )
    assert r.status_code == 422, r.text
    assert r.json()["code"] == "validation_error"
    assert [e["loc"] for e in r.json()["errors"]] == [["body", "is_admin"]]


@pytest.mark.parametrize("path", ["/v1/wallet/deposits", "/v1/transfers"])
async def test_a_misspelled_currency_moves_no_money(client: AsyncClient, path: str) -> None:
    """It used to be ignored, and the money moved in reais."""
    ana, bia = await user(client), await user(client)
    await deposit(client, ana.token, 5_000)
    before = await balances(client, ana.token)
    body = {"amount_cents": 1_000, "curency": "USD"}
    if path == "/v1/transfers":
        body["to_key"] = bia.email
    r = await client.post(path, json=body, headers={**bearer(ana.token), **idem()})
    assert r.status_code == 422, r.text
    assert await balances(client, ana.token) == before


async def test_a_refused_body_does_not_use_up_its_key(client: AsyncClient) -> None:
    headers = {**bearer((await user(client)).token), **idem()}
    wrong = {"amount_cents": 1_000, "curency": "USD"}
    r = await client.post("/v1/wallet/deposits", json=wrong, headers=headers)
    assert r.status_code == 422, r.text
    right = {"amount_cents": 1_000, "currency": "USD"}
    r = await client.post("/v1/wallet/deposits", json=right, headers=headers)
    assert r.status_code == 201, r.text
    assert "Idempotent-Replayed" not in r.headers


async def test_signup_cannot_choose_the_id_or_the_balance(client: AsyncClient) -> None:
    email = unique_email()
    body = {"name": "Eve", "email": email, "password": PASSWORD}
    extra = {"id": str(uuid4()), "balance_cents": 999_999}
    assert (await client.post("/v1/auth/signup", json=body | extra)).status_code == 422
    login = await client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 401  # no account was made
