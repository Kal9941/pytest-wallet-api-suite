"""A query parameter that a /v1 route does not declare is an error, not something to ignore."""

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import balance, bearer, deposit, idem, user

pytestmark = pytest.mark.api


async def test_every_v1_operation_refuses_an_unknown_parameter(
    app: FastAPI, client: AsyncClient
) -> None:
    me = await user(client)
    asked = 0
    for path, methods in app.openapi()["paths"].items():
        if not path.startswith("/v1/"):
            continue
        for method in methods:
            url = path.format(key=me.email, transfer_id="0" * 32)
            r = await client.request(
                method, url, params={"surprise": "1"}, headers=bearer(me.token) | idem()
            )
            asked += 1
            assert (r.status_code, r.json()["code"]) == (422, "validation_error"), (path, method)
            assert ["query", "surprise"] in [e["loc"] for e in r.json()["errors"]], (path, method)
    assert asked >= 13


@pytest.mark.parametrize("query", ["limt=5", "limit=5&limt=5", "Limit=5", "=1", "currency[]=USD"])
async def test_a_misspelled_statement_filter_is_named(client: AsyncClient, query: str) -> None:
    me = await user(client)
    r = await client.get(f"/v1/wallet/statement?{query}", headers=bearer(me.token))
    assert r.status_code == 422, r.text
    unknown = query.split("&")[-1].split("=")[0]
    assert r.json()["errors"] == [
        {"loc": ["query", unknown], "msg": "This query parameter does not exist here."}
    ]


async def test_declared_parameters_still_work(client: AsyncClient) -> None:
    me = await user(client)
    for amount in (100, 200):
        await deposit(client, me.token, amount)
    first = await client.get("/v1/wallet/statement?limit=1&currency=BRL", headers=bearer(me.token))
    assert first.status_code == 200, first.text
    params = {"limit": 1, "cursor": first.json()["next_cursor"]}
    second = await client.get("/v1/wallet/statement", params=params, headers=bearer(me.token))
    assert [i["amount_cents"] for i in second.json()["items"]] == [100]


async def test_a_refused_money_request_leaves_its_key_free(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    me = await user(client)
    body, headers = {"amount_cents": 500}, bearer(me.token) | idem("spelled-1")
    r = await client.post("/v1/wallet/deposits?curency=USD", json=body, headers=headers)
    assert r.status_code == 422
    async with owner_engine.connect() as c:
        kept = (await c.execute(text("SELECT count(*) FROM idempotency_keys"))).scalar_one()
    assert (kept, await balance(client, me.token)) == (0, 0)
    r = await client.post("/v1/wallet/deposits", json=body, headers=headers)
    assert r.status_code == 201


@pytest.mark.parametrize("path", ["/health", "/docs", "/openapi.json", "/login", "/signup"])
async def test_outside_v1_nothing_changed(client: AsyncClient, path: str) -> None:
    assert (await client.get(path, params={"utm_source": "mail"})).status_code == 200
