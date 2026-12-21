"""Test data builders that go through the public API."""

from typing import Any
from uuid import uuid4

from httpx import AsyncClient

PASSWORD = "correct horse"


def unique_email() -> str:
    return f"user-{uuid4().hex[:8]}@example.com"


async def signup(
    client: AsyncClient,
    *,
    name: str = "Kal",
    email: str | None = None,
    password: str = PASSWORD,
    alias: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"name": name, "email": email or unique_email(), "password": password}
    if alias is not None:
        body["alias"] = alias
    r = await client.post("/v1/auth/signup", json=body)
    assert r.status_code == 201, r.text
    data: dict[str, Any] = r.json()
    return data


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    r = await client.post("/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    data: dict[str, Any] = r.json()
    return data


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
