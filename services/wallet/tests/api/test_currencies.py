"""Deposits, transfers, statement and receipts in more than one currency."""

import hashlib
import json
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import balance, balances, bearer, deposit, idem, transfer, user
from tests.fakes import FakeClock

pytestmark = pytest.mark.api


async def _statement(client: AsyncClient, token: str, **params: Any) -> dict[str, Any]:
    r = await client.get("/v1/wallet/statement", params=params, headers=bearer(token))
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


async def test_wallet_lists_every_currency_in_order(client: AsyncClient) -> None:
    me = await user(client)
    r = await client.get("/v1/wallet", headers=bearer(me.token))
    assert r.json() == {
        "balance_cents": 0,
        "balances": [
            {"currency": "BRL", "balance_cents": 0},
            {"currency": "USD", "balance_cents": 0},
            {"currency": "EUR", "balance_cents": 0},
        ],
    }


async def test_deposit_changes_only_its_currency(client: AsyncClient) -> None:
    me = await user(client)
    await deposit(client, me.token, 700)
    made = await deposit(client, me.token, 500, currency="USD")
    assert (made["currency"], made["balance_cents"]) == ("USD", 500)
    assert await balances(client, me.token) == {"BRL": 700, "USD": 500, "EUR": 0}
    assert await balance(client, me.token) == 700  # the old field is still the balance in reais


async def test_transfer_moves_the_same_currency_on_both_sides(client: AsyncClient) -> None:
    ana, bia = await user(client), await user(client)
    await deposit(client, ana.token, 1_000)
    await deposit(client, ana.token, 1_000, currency="EUR")
    r = await transfer(client, ana.token, bia.email, 300, currency="EUR")
    assert r.status_code == 201, r.text
    assert (r.json()["currency"], r.json()["balance_cents"]) == ("EUR", 700)
    assert await balances(client, ana.token) == {"BRL": 1_000, "USD": 0, "EUR": 700}
    assert await balances(client, bia.token) == {"BRL": 0, "USD": 0, "EUR": 300}


async def test_money_in_another_currency_does_not_cover_a_transfer(client: AsyncClient) -> None:
    ana, bia = await user(client), await user(client)
    await deposit(client, ana.token, 100_000)
    r = await transfer(client, ana.token, bia.email, 1, currency="USD")
    assert (r.status_code, r.json()["code"]) == (422, "insufficient_funds")
    assert await balances(client, ana.token) == {"BRL": 100_000, "USD": 0, "EUR": 0}


async def test_receipt_shows_its_currency_to_both_people_and_nobody_else(
    client: AsyncClient,
) -> None:
    ana, bia, eve = await user(client), await user(client), await user(client)
    await deposit(client, ana.token, 1_000, currency="USD")
    sent = (await transfer(client, ana.token, bia.email, 300, currency="USD")).json()
    for person, direction in ((ana, "sent"), (bia, "received")):
        r = await client.get(f"/v1/transfers/{sent['id']}", headers=bearer(person.token))
        assert r.status_code == 200, r.text
        assert (r.json()["currency"], r.json()["direction"]) == ("USD", direction)
    r = await client.get(f"/v1/transfers/{sent['id']}", headers=bearer(eve.token))
    assert r.status_code == 404


async def test_statement_shows_one_currency_and_pages_inside_it(client: AsyncClient) -> None:
    me = await user(client)
    for n in range(3):
        await deposit(client, me.token, 100 + n)
        await deposit(client, me.token, 200 + n, currency="USD")
    first = await _statement(client, me.token, currency="USD", limit=2)
    rest = await _statement(client, me.token, currency="USD", limit=2, cursor=first["next_cursor"])
    items = first["items"] + rest["items"]
    assert [i["amount_cents"] for i in items] == [202, 201, 200]
    assert {i["currency"] for i in items} == {"USD"}
    assert rest["next_cursor"] is None
    reais = await _statement(client, me.token)
    assert [i["amount_cents"] for i in reais["items"]] == [102, 101, 100]
    assert {(i["currency"], i["conversion"]) for i in reais["items"]} == {("BRL", None)}


@pytest.mark.parametrize("currency", ["JPY", "usd", "", None, 1])
async def test_unknown_currency_is_refused(client: AsyncClient, currency: Any) -> None:
    me, other = await user(client), await user(client)
    headers = bearer(me.token)
    answers: list[Response] = [
        await client.post(
            "/v1/wallet/deposits",
            json={"amount_cents": 500, "currency": currency},
            headers=headers | idem(),
        ),
        await client.post(
            "/v1/transfers",
            json={"to_key": other.email, "amount_cents": 1, "currency": currency},
            headers=headers | idem(),
        ),
    ]
    if currency is not None:  # a query parameter has no null
        answers.append(
            await client.get("/v1/wallet/statement", params={"currency": currency}, headers=headers)
        )
    assert {(r.status_code, r.json()["code"]) for r in answers} == {(422, "validation_error")}


async def test_same_key_with_another_currency_is_refused(client: AsyncClient) -> None:
    me = await user(client)
    await deposit(client, me.token, 500, key="one-key-1")
    r = await client.post(
        "/v1/wallet/deposits",
        json={"amount_cents": 500, "currency": "USD"},
        headers=bearer(me.token) | idem("one-key-1"),
    )
    assert (r.status_code, r.json()["code"]) == (422, "idempotency_key_reused")


async def test_naming_the_default_currency_is_the_same_request(client: AsyncClient) -> None:
    me = await user(client)
    first = await deposit(client, me.token, 500, key="one-key-1")
    assert await deposit(client, me.token, 500, key="one-key-1", currency="BRL") == first
    assert await balance(client, me.token) == 500


@pytest.mark.parametrize(
    ("path", "body", "stored"),
    [
        ("/v1/wallet/deposits", {"amount_cents": 500}, {"amount_cents": 500}),
        (
            "/v1/transfers",
            {"to_key": "bia", "amount_cents": 5},
            {"amount_cents": 5, "description": None, "to_key": "bia"},
        ),
    ],
)
async def test_a_key_stored_by_v06_is_replayed(
    client: AsyncClient,
    owner_engine: AsyncEngine,
    clock: FakeClock,
    path: str,
    body: dict[str, Any],
    stored: dict[str, Any],
) -> None:
    """A retry that crosses the upgrade. The hash is written out as v0.6 computed it."""
    me = await user(client)
    canonical = json.dumps(stored, sort_keys=True, separators=(",", ":"))
    async with owner_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO idempotency_keys (user_id, key, fingerprint, status, lease_id,"
                " response_status, response_body, locked_until, expires_at)"
                " VALUES (:u, 'from-v06-1', :fp, 'completed', gen_random_uuid(), 201,"
                " '{\"kept\": true}', :now, CAST(:now AS timestamptz) + interval '1 day')"
            ),
            {
                "u": me.id,
                "fp": hashlib.sha256(f"POST {path}\n{canonical}".encode()).hexdigest(),
                "now": clock.now(),
            },
        )
    r = await client.post(path, json=body, headers=bearer(me.token) | idem("from-v06-1"))
    assert (r.status_code, r.json()) == (201, {"kept": True})
    assert r.headers["Idempotent-Replayed"] == "true"
