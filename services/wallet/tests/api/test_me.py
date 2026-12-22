from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from httpx import AsyncClient

from tests.factories import bearer, login, signup
from wallet.core.config import Settings
from wallet.core.security import create_access_token

pytestmark = pytest.mark.api


async def test_me_returns_the_profile(client: AsyncClient) -> None:
    created = await signup(client, name="Kal", email="kal@example.com", alias="kal.m")
    t = await login(client, "kal@example.com")
    r = await client.get("/v1/me", headers=bearer(t["access_token"]))
    assert r.status_code == 200
    assert r.json() == created


@pytest.mark.parametrize("header", [None, "Token abc", "Bearer", "Bearer ", "Bearer not.a.jwt"])
async def test_me_rejects_missing_or_malformed_auth(
    client: AsyncClient, header: str | None
) -> None:
    headers = {} if header is None else {"Authorization": header}
    r = await client.get("/v1/me", headers=headers)
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"


async def test_me_rejects_expired_and_forged_tokens(
    client: AsyncClient, settings: Settings
) -> None:
    created = await signup(client)
    uid = UUID(created["id"])
    expired = create_access_token(uid, settings, now=datetime.now(UTC) - timedelta(seconds=901))
    forged = jwt.encode({"sub": str(uid), "exp": 2**40}, "y" * 32, "HS256")
    for token in (expired, forged):
        r = await client.get("/v1/me", headers=bearer(token))
        assert r.status_code == 401
        assert r.json()["code"] == "unauthorized"


async def test_me_rejects_a_valid_token_for_an_unknown_user(
    client: AsyncClient, settings: Settings
) -> None:
    r = await client.get("/v1/me", headers=bearer(create_access_token(uuid4(), settings)))
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"


@pytest.mark.parametrize("scheme", ["bearer", "BEARER", "BeArEr"])
async def test_bearer_scheme_is_case_insensitive(client: AsyncClient, scheme: str) -> None:
    created = await signup(client)
    tokens = await login(client, created["email"])
    r = await client.get("/v1/me", headers={"Authorization": f"{scheme} {tokens['access_token']}"})
    assert r.status_code == 200, r.text


async def test_alg_none_access_token_is_rejected(client: AsyncClient) -> None:
    created = await signup(client)
    unsigned = jwt.encode({"sub": created["id"], "exp": 2**40}, None, algorithm="none")
    r = await client.get("/v1/me", headers=bearer(unsigned))
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"
