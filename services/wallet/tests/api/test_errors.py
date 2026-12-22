import pytest
from httpx import ASGITransport, AsyncClient

from wallet.core.config import Settings
from wallet.main import create_app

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
    assert r.headers["allow"] == "POST"


async def test_malformed_body_is_problem_details(client: AsyncClient) -> None:
    r = await client.post(
        "/v1/auth/login", content=b'{"email": "\xff"}', headers={"content-type": "application/json"}
    )
    assert r.status_code == 400
    assert r.headers["content-type"].startswith(PROBLEM)
    assert r.json()["code"] == "bad_request"


async def test_unexpected_errors_are_problem_details(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.get("/boom")
    assert r.status_code == 500
    assert r.headers["content-type"].startswith(PROBLEM)
    assert r.json()["code"] == "internal_error"
    assert "secret internal detail" not in r.text


NUL_CASES = [
    (
        "post",
        "/v1/auth/signup",
        {"name": "Ka\x00l", "email": "nul@example.com", "password": "correct horse"},
    ),
    ("post", "/v1/auth/login", {"email": "a\x00b@example.com", "password": "correct horse"}),
]


@pytest.mark.parametrize(("method", "path", "body"), NUL_CASES)
async def test_nul_characters_are_rejected_on_public_routes(
    client: AsyncClient, method: str, path: str, body: dict[str, str]
) -> None:
    r = await client.request(method, path, json=body)
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
