"""Login and logout pages."""

import hashlib
from http.cookies import SimpleCookie

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import signup, unique_email
from tests.web.helpers import COOKIE, post_login, sign_in

pytestmark = pytest.mark.web


def session_cookie(r: Response) -> dict[str, str]:
    morsel = SimpleCookie(r.headers["set-cookie"])[COOKIE]
    return {"value": morsel.value} | {k: v for k, v in morsel.items() if v}


async def test_login_page_is_served(web: AsyncClient) -> None:
    r = await web.get("/login")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/html; charset=utf-8"
    assert "Welcome back" in r.text
    assert "Your session ended" not in r.text


async def test_login_opens_a_session(
    web: AsyncClient, client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    created = await signup(client)
    r = await post_login(web, created["email"])
    assert (r.status_code, r.headers["location"]) == (303, "/")
    cookie = session_cookie(r)
    token = cookie.pop("value")
    assert cookie == {
        "httponly": True,
        "secure": True,
        "samesite": "lax",
        "path": "/",
        "max-age": "604800",
    }
    async with owner_engine.connect() as c:
        stored = (await c.execute(text("SELECT token_hash FROM refresh_tokens"))).scalars().all()
    assert stored == [hashlib.sha256(token.encode()).hexdigest()]


async def test_cookie_is_not_secure_when_configured_off(
    app: FastAPI, web: AsyncClient, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app.state.settings, "session_cookie_secure", False)
    created = await signup(client)
    assert "secure" not in session_cookie(await post_login(web, created["email"]))


async def test_login_refusals_are_shown(web: AsyncClient, client: AsyncClient) -> None:
    known, unknown = (await signup(client))["email"], unique_email()
    wrong = await post_login(web, known, "not the password")
    nobody = await post_login(web, unknown, "not the password")
    assert wrong.status_code == nobody.status_code == 401
    assert "Email or password is incorrect." in wrong.text
    assert f'value="{known}"' in wrong.text
    assert "not the password" not in wrong.text
    assert wrong.text.replace(known, "") == nobody.text.replace(unknown, "")
    assert "set-cookie" not in wrong.headers


@pytest.mark.parametrize("email", ["", "a" * 321, "nul\x00@example.com"])
async def test_unusable_email_is_an_ordinary_refusal(web: AsyncClient, email: str) -> None:
    r = await post_login(web, email)
    assert r.status_code == 401
    assert "Email or password is incorrect." in r.text


async def test_sixth_failure_says_when_to_retry(web: AsyncClient, client: AsyncClient) -> None:
    email = (await signup(client))["email"]
    for _ in range(5):
        assert (await post_login(web, email, "wrong password")).status_code == 401
    r = await post_login(web, email)
    assert (r.status_code, r.headers["retry-after"]) == (429, "900")
    assert "Too many attempts" in r.text
    assert "Try again in 15 minutes." in r.text


async def test_open_session_skips_the_login_page(web: AsyncClient, client: AsyncClient) -> None:
    await sign_in(web, (await signup(client))["email"])
    r = await web.get("/login")
    assert (r.status_code, r.headers["location"]) == (303, "/")


async def test_logout_revokes_in_the_database(web: AsyncClient, client: AsyncClient) -> None:
    await sign_in(web, (await signup(client))["email"])
    old = web.cookies[COOKIE]
    r = await web.post("/logout")
    assert (r.status_code, r.headers["location"]) == (303, "/login")
    assert COOKIE not in web.cookies
    again = await web.get("/", headers={"Cookie": f"{COOKIE}={old}"})
    assert again.status_code == 303
    twice = await web.post("/logout", headers={"Cookie": f"{COOKIE}={old}"})
    assert (twice.status_code, twice.headers["location"]) == (303, "/login")
