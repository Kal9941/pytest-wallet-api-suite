import pytest
from httpx import AsyncClient

from tests.factories import PASSWORD, signup

pytestmark = pytest.mark.api


async def test_login_accepts_email_variants(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    r = await client.post(
        "/v1/auth/login", json={"email": "  KAL@example.com ", "password": PASSWORD}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["access_token"] and body["refresh_token"]


async def test_login_failures_are_identical(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    a = await client.post(
        "/v1/auth/login", json={"email": "kal@example.com", "password": "wrong horse"}
    )
    b = await client.post(
        "/v1/auth/login", json={"email": "ghost@example.com", "password": "wrong horse"}
    )
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()
    assert a.json()["code"] == "invalid_credentials"


async def test_login_matches_accented_email_in_any_unicode_form(client: AsyncClient) -> None:
    await signup(client, email="jos\u00e9@example.com")  # composed é (NFC)
    r = await client.post(
        "/v1/auth/login", json={"email": "JOSE\u0301@example.com", "password": PASSWORD}
    )  # decomposed e + combining accent (NFD)
    assert r.status_code == 200
