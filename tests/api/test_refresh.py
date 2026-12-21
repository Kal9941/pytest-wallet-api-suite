from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import login, signup

pytestmark = pytest.mark.api


async def _refresh(client: AsyncClient, token: str) -> tuple[int, dict[str, Any]]:
    r = await client.post("/v1/auth/refresh", json={"refresh_token": token})
    return r.status_code, r.json()


async def test_refresh_rotates_the_pair(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    t1 = await login(client, "kal@example.com")
    status, t2 = await _refresh(client, t1["refresh_token"])
    assert status == 200
    assert t2["refresh_token"] != t1["refresh_token"]
    assert t2["access_token"] and t2["expires_in"] == 900
    status, _ = await _refresh(client, t2["refresh_token"])
    assert status == 200


async def test_reusing_a_rotated_refresh_token_revokes_the_family(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    t1 = await login(client, "kal@example.com")
    _, t2 = await _refresh(client, t1["refresh_token"])
    status, body = await _refresh(client, t1["refresh_token"])
    assert status == 401
    assert body["code"] == "token_reused"
    status, body = await _refresh(client, t2["refresh_token"])
    assert status == 401
    assert body["code"] == "invalid_refresh_token"


async def test_reuse_does_not_touch_other_sessions(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    phone = await login(client, "kal@example.com")
    laptop = await login(client, "kal@example.com")
    await _refresh(client, phone["refresh_token"])
    await _refresh(client, phone["refresh_token"])  # reuse → phone family revoked
    status, _ = await _refresh(client, laptop["refresh_token"])
    assert status == 200


async def test_logout_revokes_the_refresh_token(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    t = await login(client, "kal@example.com")
    r = await client.post("/v1/auth/logout", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 204
    status, body = await _refresh(client, t["refresh_token"])
    assert status == 401
    assert body["code"] == "invalid_refresh_token"


@pytest.mark.parametrize("path", ["/v1/auth/refresh", "/v1/auth/logout"])
async def test_unknown_refresh_token_is_401(client: AsyncClient, path: str) -> None:
    r = await client.post(path, json={"refresh_token": "not-a-real-token"})
    assert r.status_code == 401
    assert r.json()["code"] == "invalid_refresh_token"


async def test_logout_with_a_rotated_token_revokes_the_family(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    t1 = await login(client, "kal@example.com")
    _, t2 = await _refresh(client, t1["refresh_token"])
    r = await client.post("/v1/auth/logout", json={"refresh_token": t1["refresh_token"]})
    assert r.status_code == 401
    assert r.json()["code"] == "token_reused"
    status, body = await _refresh(client, t2["refresh_token"])
    assert status == 401
    assert body["code"] == "invalid_refresh_token"


async def test_expired_refresh_token_is_rejected(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    await signup(client, email="kal@example.com")
    t1 = await login(client, "kal@example.com")
    async with owner_engine.begin() as c:
        await c.execute(text("UPDATE refresh_tokens SET expires_at = now() - interval '1 second'"))
    status, body = await _refresh(client, t1["refresh_token"])
    assert status == 401
    assert body["code"] == "invalid_refresh_token"
