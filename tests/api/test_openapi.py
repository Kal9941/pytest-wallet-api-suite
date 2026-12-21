import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.api

V01_ROUTES = {
    "/health",
    "/v1/auth/signup",
    "/v1/auth/login",
    "/v1/auth/refresh",
    "/v1/auth/logout",
    "/v1/me",
    "/v1/wallet",
    "/v1/wallet/deposits",
    "/v1/keys/{key}",
    "/v1/transfers",
    "/v1/wallet/statement",
}


async def test_openapi_lists_every_v01_route(client: AsyncClient) -> None:
    r = await client.get("/openapi.json")
    assert r.status_code == 200
    assert set(r.json()["paths"]) >= V01_ROUTES
