"""Guards every HTML route shares."""

import ast
from pathlib import Path

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

import wallet
from tests.factories import signup
from tests.web.helpers import post_login, sign_in
from wallet.services import auth
from wallet.web.app import ROUTERS

pytestmark = pytest.mark.web

SRC = Path(wallet.__file__).parent
CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; "
    "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)
POSTS = [
    route.path
    for router in ROUTERS
    for route in router.routes
    if isinstance(route, APIRoute) and "POST" in (route.methods or ())
]
TABLES = (
    "users",
    "refresh_tokens",
    "ledger_entries",
    "transfers",
    "idempotency_keys",
    "quotes",
    "conversions",
)


async def snapshot(owner_engine: AsyncEngine) -> list[int]:
    async with owner_engine.connect() as c:
        return [
            (await c.execute(text(f"SELECT count(*) FROM {t}"))).scalar_one()  # noqa: S608
            for t in TABLES
        ]


def test_there_are_posts_to_guard() -> None:
    assert {"/login", "/logout"} <= set(POSTS)


@pytest.mark.parametrize("path", POSTS)
@pytest.mark.parametrize(
    "origin",
    [None, "null", "https://evil.example", "https://test:8443", "https://test.evil.example"],
)
async def test_post_needs_the_same_origin(
    web: AsyncClient, client: AsyncClient, owner_engine: AsyncEngine, path: str, origin: str | None
) -> None:
    await sign_in(web, (await signup(client))["email"])
    before = await snapshot(owner_engine)
    del web.headers["Origin"]
    r = await web.post(path, headers={} if origin is None else {"Origin": origin})
    assert r.status_code == 403
    assert await snapshot(owner_engine) == before
    assert (await web.get("/")).status_code == 200  # the session survived


@pytest.mark.parametrize("path", ["/login", "/"])
async def test_security_headers(web: AsyncClient, path: str) -> None:
    r = await web.get(path)
    assert r.headers["content-security-policy"] == CSP
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "same-origin"
    assert r.headers["cache-control"] == "no-store"


async def test_pages_carry_no_inline_code(web: AsyncClient) -> None:
    page = (await web.get("/login")).text
    assert " style=" not in page
    assert "<style" not in page
    assert " onclick=" not in page
    assert page.count("<script") == page.count("<script src=")


async def test_unexpected_error_page_hides_internals(
    web: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(auth, "login", broken)
    r = await post_login(web, "ana@example.com")
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("text/html")
    assert "Something went wrong" in r.text
    assert "secret detail" not in r.text


@pytest.mark.parametrize(
    "path", ["/login", "/signup", "/deposits", "/transfer/review", "/transfer"]
)
async def test_malformed_form_is_a_400_page(
    web: AsyncClient, client: AsyncClient, path: str
) -> None:
    await sign_in(web, (await signup(client))["email"])
    r = await web.post(
        path, content=b"not a form", headers={"Content-Type": "multipart/form-data; boundary=x"}
    )
    assert r.status_code == 400
    assert r.headers["content-type"].startswith("text/html")
    assert r.headers["content-security-policy"] == CSP
    assert "Something went wrong" in r.text


async def test_unknown_paths_and_the_api_keep_problem_json(web: AsyncClient) -> None:
    for path, status in (("/nope", 404), ("/v1/me", 401)):
        r = await web.get(path)
        assert (r.status_code, r.headers["content-type"]) == (status, "application/problem+json")


async def test_openapi_has_no_html_route(web: AsyncClient) -> None:
    paths = (await web.get("/openapi.json")).json()["paths"]
    assert [p for p in paths if not p.startswith("/v1/")] == ["/health"]


@pytest.mark.parametrize(
    "path", ["app.css", "app.js", "vendor/htmx-2.0.11.min.js", "fonts/Geist-Variable.woff2"]
)
async def test_static_files_are_served(web: AsyncClient, path: str) -> None:
    assert (await web.get(f"/static/{path}")).status_code == 200


def test_layers_do_not_import_web() -> None:
    files = [f for d in ("api", "services", "repositories") for f in (SRC / d).glob("*.py")]
    assert len(files) > 15
    for file in files:
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("wallet.web"), file
