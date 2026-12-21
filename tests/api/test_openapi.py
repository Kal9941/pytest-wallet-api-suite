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


@pytest.mark.parametrize("path", ["/v1/wallet/deposits", "/v1/transfers"])
async def test_openapi_documents_idempotency_responses(client: AsyncClient, path: str) -> None:
    op = (await client.get("/openapi.json")).json()["paths"][path]["post"]
    responses = op["responses"]
    assert {"201", "409", "422"} <= set(responses)
    assert "Idempotent-Replayed" in responses["201"]["headers"]
    assert "idempotency_in_progress" in responses["409"]["description"]
    assert "idempotency_key_reused" in responses["422"]["description"]
    header = next(p for p in op["parameters"] if p["name"] == "Idempotency-Key")
    assert header["in"] == "header"
    assert header["required"] is True


async def test_openapi_documents_transfer_refusals(client: AsyncClient) -> None:
    responses = (await client.get("/openapi.json")).json()["paths"]["/v1/transfers"]["post"][
        "responses"
    ]
    assert "daily_limit_exceeded" in responses["422"]["description"]
    assert "concurrent_update" in responses["409"]["description"]
