import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import bearer, user

pytestmark = pytest.mark.api

EXPECTED = {"name": "Bia", "masked_email": "b***@example.com"}


@pytest.mark.parametrize(
    "key", ["%20BIA@Example.com%20", "bia@example.com", "%20BIA.S%20", "bia.s"]
)
async def test_lookup_resolves_email_and_alias_variants(client: AsyncClient, key: str) -> None:
    await user(client, name="Bia", email="bia@example.com", alias="bia.s")
    me = await user(client)
    r = await client.get(f"/v1/keys/{key}", headers=bearer(me.token))
    assert r.status_code == 200
    assert r.json() == EXPECTED


async def test_lookup_returns_no_id_or_balance(client: AsyncClient) -> None:
    target = await user(client, name="Bia", email="bia@example.com")
    me = await user(client)
    r = await client.get("/v1/keys/bia@example.com", headers=bearer(me.token))
    assert set(r.json()) == {"name", "masked_email"}
    assert target.id not in r.text


@pytest.mark.parametrize("key", ["ghost@example.com", "ghost.alias"])
async def test_lookup_unknown_key_is_404(client: AsyncClient, key: str) -> None:
    me = await user(client)
    r = await client.get(f"/v1/keys/{key}", headers=bearer(me.token))
    assert r.status_code == 404
    assert r.json()["code"] == "key_not_found"


async def test_lookup_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/v1/keys/bia@example.com")
    assert r.status_code == 401


async def test_lookup_rejects_nul_characters(client: AsyncClient) -> None:
    me = await user(client)
    r = await client.get("/v1/keys/a%00b", headers=bearer(me.token))
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


async def test_deleted_user_cannot_look_up_keys(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    await user(client, name="Bia", email="bia@example.com")
    gone = await user(client)
    async with owner_engine.begin() as c:
        await c.execute(text("DELETE FROM users WHERE id = :id"), {"id": gone.id})
    r = await client.get("/v1/keys/bia@example.com", headers=bearer(gone.token))
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"
