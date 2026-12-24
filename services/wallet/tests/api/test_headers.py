"""Two headers on every answer of the service, whoever writes it."""

import pytest
from httpx import ASGITransport, AsyncClient

from wallet.core.config import Settings
from wallet.main import create_app

pytestmark = pytest.mark.api

HEADERS = {"x-content-type-options": "nosniff", "cross-origin-resource-policy": "same-origin"}


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("GET", "/health", 200),
        ("GET", "/openapi.json", 200),
        ("GET", "/v1/me", 401),
        ("GET", "/v1/nope", 404),
        ("DELETE", "/v1/me", 405),
        ("POST", "/v1/auth/login", 422),
        ("GET", "/login", 200),
        ("GET", "/static/app.css", 200),
        ("GET", "/boom", 500),
    ],
)
async def test_every_answer_carries_the_headers(
    settings: Settings, method: str, path: str, status: int
) -> None:
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        r = await c.request(method, path)
    assert r.status_code == status
    for name, value in HEADERS.items():
        assert r.headers.get_list(name) == [value], name
