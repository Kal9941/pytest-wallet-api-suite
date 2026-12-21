import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.api

PROBLEM = "application/problem+json"


async def test_validation_errors_are_problem_details(client: AsyncClient) -> None:
    r = await client.post("/v1/auth/signup", json={})
    assert r.status_code == 422
    assert r.headers["content-type"].startswith(PROBLEM)
    body = r.json()
    assert body["code"] == "validation_error"
    assert body["status"] == 422
    assert body["type"].endswith("/validation_error")
    assert body["title"] and body["detail"]
    assert {"loc", "msg"} <= set(body["errors"][0])


async def test_unknown_route_is_problem_details(client: AsyncClient) -> None:
    r = await client.get("/v1/nope")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith(PROBLEM)
    assert r.json()["status"] == 404


async def test_wrong_method_is_problem_details(client: AsyncClient) -> None:
    r = await client.get("/v1/auth/signup")
    assert r.status_code == 405
    assert r.headers["content-type"].startswith(PROBLEM)
