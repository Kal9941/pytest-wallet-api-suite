"""A receipt opens for its two parties, and for nobody else it exists at all."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import deposit, transfer, user
from tests.web.helpers import sign_in

pytestmark = pytest.mark.web


async def test_receipt_for_both_parties(
    web: AsyncClient, client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    ana = await user(client, name="Ana Souza", email="ana@example.com")
    bia = await user(client, name="Bia Reis", email="bia@example.com")
    await deposit(client, ana.token, 100_000)
    transfer_id = (await transfer(client, ana.token, bia.email, 15_050, "Tickets")).json()["id"]
    async with owner_engine.begin() as c:
        await c.execute(
            text("UPDATE transfers SET created_at = :at"),
            {"at": datetime(2026, 12, 22, 2, 30, tzinfo=UTC)},
        )
    for person, title in ((ana, "Sent to Bia Reis"), (bia, "Received from Ana Souza")):
        web.cookies.clear()
        await sign_in(web, person.email)
        r = await web.get(f"/receipts/{transfer_id}")
        assert r.status_code == 200
        for shown in (
            title,
            "R$ 150,50",
            "a***@example.com",
            "b***@example.com",
            "Tickets",
            "21 Dec 2026, 23:30",
            transfer_id,
        ):
            assert shown in r.text
        assert ana.email not in r.text
        assert bia.email not in r.text


async def test_receipt_hidden_from_others(web: AsyncClient, client: AsyncClient) -> None:
    ana, bia, eve = await user(client), await user(client), await user(client)
    await deposit(client, ana.token, 1_000)
    real = (await transfer(client, ana.token, bia.email, 500)).json()["id"]
    await sign_in(web, eve.email)
    answers = [await web.get(f"/receipts/{i}") for i in (real, uuid4(), "not-an-id")]
    assert [r.status_code for r in answers] == [404] * 3
    assert len({r.content for r in answers}) == 1
    assert "Receipt not found" in answers[0].text
