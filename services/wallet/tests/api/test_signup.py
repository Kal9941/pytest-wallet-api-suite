from typing import Any

import pytest
from httpx import AsyncClient

from tests.factories import PASSWORD, balance, signup, unique_email, user

pytestmark = pytest.mark.api


async def test_signup_creates_user_with_email_key_and_optional_alias(client: AsyncClient) -> None:
    r = await client.post(
        "/v1/auth/signup",
        json={
            "name": "  Kal ",
            "email": " Kal@Example.COM ",
            "password": PASSWORD,
            "alias": " Kal.M ",
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "kal@example.com"
    assert body["name"] == "Kal"
    assert {(k["type"], k["value"]) for k in body["keys"]} == {
        ("email", "kal@example.com"),
        ("alias", "kal.m"),
    }
    assert "password" not in r.text and "password_hash" not in r.text


async def test_signup_without_alias_has_only_the_email_key(client: AsyncClient) -> None:
    body = await signup(client, email="solo@example.com")
    assert body["keys"] == [{"type": "email", "value": "solo@example.com"}]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("password", "x" * 7),
        ("password", "x" * 129),
        ("name", "   "),
        ("name", "x" * 81),
        ("alias", "ab"),
        ("alias", "a" * 31),
        ("alias", "kal-m"),
        ("email", "not-an-email"),
    ],
)
async def test_signup_rejects_out_of_bounds_fields(
    client: AsyncClient, field: str, value: str
) -> None:
    body: dict[str, Any] = {"name": "Kal", "email": unique_email(), "password": PASSWORD}
    body[field] = value
    r = await client.post("/v1/auth/signup", json=body)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("password", "x" * 8),
        ("password", "x" * 128),
        ("name", "x" * 80),
        ("alias", "abc"),
        ("alias", "a" * 30),
    ],
)
async def test_signup_accepts_the_bounds(client: AsyncClient, field: str, value: str) -> None:
    body: dict[str, Any] = {"name": "Kal", "email": unique_email(), "password": PASSWORD}
    body[field] = value
    r = await client.post("/v1/auth/signup", json=body)
    assert r.status_code == 201, r.text


async def test_duplicate_email_is_409_case_insensitive(client: AsyncClient) -> None:
    await signup(client, email="kal@example.com")
    r = await client.post(
        "/v1/auth/signup", json={"name": "Other", "email": " KAL@example.com", "password": PASSWORD}
    )
    assert r.status_code == 409
    assert r.json()["code"] == "email_taken"


@pytest.mark.parametrize(
    "name", [" " + "x" * 80, "x" * 80 + " ", " " + "x" * 80 + " "], ids=["left", "right", "both"]
)
async def test_name_limit_counts_the_spaces_that_were_sent(client: AsyncClient, name: str) -> None:
    body = {"name": name, "email": unique_email(), "password": PASSWORD}
    r = await client.post("/v1/auth/signup", json=body)
    assert r.status_code == 422
    assert [e["loc"] for e in r.json()["errors"]] == [["body", "name"]]


async def test_duplicate_alias_is_409_case_insensitive(client: AsyncClient) -> None:
    await signup(client, alias="kal.m")
    r = await client.post(
        "/v1/auth/signup",
        json={"name": "Other", "email": unique_email(), "password": PASSWORD, "alias": "KAL.M"},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "alias_taken"


async def test_signup_starts_with_zero_balance(client: AsyncClient) -> None:
    u = await user(client)
    assert await balance(client, u.token) == 0
