from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from tests.factories import bearer, deposit, transfer, user

pytestmark = pytest.mark.api


@pytest.fixture
async def ana_and_bia(client: AsyncClient) -> tuple[SimpleNamespace, SimpleNamespace]:
    ana = await user(client, name="Ana", email="ana@example.com")
    bia = await user(client, name="Bia", email="bia@example.com")
    await deposit(client, ana.token, 1_000)
    return ana, bia


async def test_sender_reads_the_receipt(
    client: AsyncClient, ana_and_bia: tuple[SimpleNamespace, SimpleNamespace]
) -> None:
    ana, bia = ana_and_bia
    sent = (await transfer(client, ana.token, bia.email, 300, "lunch")).json()
    r = await client.get(f"/v1/transfers/{sent['id']}", headers=bearer(ana.token))
    assert r.status_code == 200, r.text
    assert r.json() == {
        "id": sent["id"],
        "currency": "BRL",
        "amount_cents": 300,
        "description": "lunch",
        "status": "completed",
        "created_at": sent["created_at"],
        "direction": "sent",
        "from": {"name": "Ana", "masked_email": "a***@example.com"},
        "to": {"name": "Bia", "masked_email": "b***@example.com"},
    }


async def test_transfer_without_description_has_null(
    client: AsyncClient, ana_and_bia: tuple[SimpleNamespace, SimpleNamespace]
) -> None:
    ana, bia = ana_and_bia
    sent = (await transfer(client, ana.token, bia.email, 300)).json()
    r = await client.get(f"/v1/transfers/{sent['id']}", headers=bearer(ana.token))
    assert r.status_code == 200, r.text
    assert r.json()["description"] is None


async def test_malformed_id_is_422(client: AsyncClient) -> None:
    me = await user(client)
    r = await client.get("/v1/transfers/not-a-uuid", headers=bearer(me.token))
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
