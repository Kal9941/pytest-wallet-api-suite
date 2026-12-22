"""Who may open a page: a live row in the database decides, not the cookie's existence."""

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import signup
from tests.web.helpers import COOKIE, sign_in

pytestmark = pytest.mark.web

ENDED = "/login?ended=1"


async def test_signed_in_user_opens_the_home(web: AsyncClient, client: AsyncClient) -> None:
    await sign_in(web, (await signup(client))["email"])
    assert (await web.get("/")).status_code == 200


async def test_page_without_session_goes_to_login(web: AsyncClient) -> None:
    first = await web.get("/")
    assert (first.status_code, first.headers["location"]) == (303, "/login")
    dead = await web.get("/", headers={"Cookie": f"{COOKIE}=dead"})
    assert (dead.status_code, dead.headers["location"]) == (303, ENDED)
    assert f"{COOKIE}=" in dead.headers["set-cookie"]  # cleared
    assert "Max-Age=0" in dead.headers["set-cookie"]
    assert "Your session ended" in (await web.get(ENDED)).text


async def test_htmx_request_without_session_redirects_the_browser(web: AsyncClient) -> None:
    r = await web.get("/", headers={"HX-Request": "true", "Cookie": f"{COOKIE}=dead"})
    assert (r.status_code, r.headers["hx-redirect"]) == (401, ENDED)


@pytest.mark.parametrize(
    "kill",
    [
        "UPDATE refresh_tokens SET token_hash = repeat('0', 64)",
        "UPDATE refresh_tokens SET revoked_at = now()",
        "UPDATE refresh_tokens SET expires_at = now()",
        "DELETE FROM users",
    ],
    ids=["forged", "revoked", "expired", "deleted-user"],
)
async def test_dead_sessions_are_refused(
    web: AsyncClient, client: AsyncClient, owner_engine: AsyncEngine, kill: str
) -> None:
    await sign_in(web, (await signup(client))["email"])
    async with owner_engine.begin() as c:
        await c.execute(text(kill))
    r = await web.get("/")
    assert (r.status_code, r.headers["location"]) == (303, ENDED)


async def test_api_ignores_the_session_cookie(web: AsyncClient, client: AsyncClient) -> None:
    await sign_in(web, (await signup(client))["email"])
    assert COOKIE in web.cookies
    r = await web.get("/v1/me")
    assert (r.status_code, r.json()["code"]) == (401, "unauthorized")
