"""Signup page."""

import pytest
from httpx import AsyncClient, Response

from tests.factories import PASSWORD, signup, unique_email
from tests.web.helpers import COOKIE, field, post_login

pytestmark = pytest.mark.web


async def post_signup(web: AsyncClient, **overrides: str) -> Response:
    form = {"name": "Ana Souza", "email": unique_email(), "password": PASSWORD, "alias": ""}
    return await web.post("/signup", data=form | overrides)


async def test_signup_page_is_served(web: AsyncClient) -> None:
    r = await web.get("/signup")
    assert r.status_code == 200
    assert "Open your wallet" in r.text


async def test_signup_lands_on_home_signed_in(web: AsyncClient) -> None:
    r = await post_signup(web, email="Ana@Example.com", alias="ana.souza")
    assert (r.status_code, r.headers["location"]) == (303, "/")
    home = (await web.get("/")).text
    for text in ("Ana, your balance", "R$ 0,00", "ana@example.com", "ana.souza", "No activity yet"):
        assert text in home


@pytest.mark.parametrize(
    ("name", "value", "status", "message"),
    [
        ("name", "   ", 422, "Enter a name of up to 80 characters."),
        ("email", "not-an-email", 422, "Enter a valid email."),
        ("password", "1234567", 422, "Use 8 to 128 characters."),
        ("alias", "a!", 422, "Use 3 to 30 characters: a to z, 0 to 9, dot or underscore."),
        ("email", "taken@example.com", 409, "An account with this email already exists."),
        ("alias", "taken", 409, "This alias is already in use."),
    ],
)
async def test_signup_errors_sit_on_their_field(
    web: AsyncClient, client: AsyncClient, name: str, value: str, status: int, message: str
) -> None:
    await signup(client, email="taken@example.com", alias="taken")
    sent = {"name": "Ana Souza", "email": "ana@example.com", "password": PASSWORD, "alias": "ana.s"}
    sent[name] = value
    r = await web.post("/signup", data=sent)
    assert r.status_code == status
    assert COOKIE not in web.cookies
    for each in ("name", "email", "password", "alias"):
        shown = field(r.text, each)
        assert shown["value"] == ("" if each == "password" else sent[each])
        assert shown.get("aria-invalid") == ("true" if each == name else None)
        assert shown["error"] == (message if each == name else None)


async def test_signup_without_login_goes_to_login(web: AsyncClient) -> None:
    email = unique_email()
    for _ in range(6):  # fills the login limit of an address that has no account yet
        await post_login(web, email, "wrong password")
    r = await post_signup(web, email=email)
    assert (r.status_code, r.headers["location"]) == (303, "/login")
    assert COOKIE not in web.cookies
    assert field((await post_signup(web, email=email)).text, "email")["error"]  # it exists


async def test_open_session_skips_the_signup_page(web: AsyncClient) -> None:
    await post_signup(web)
    r = await web.get("/signup")
    assert (r.status_code, r.headers["location"]) == (303, "/")


async def test_throttled_signup_says_when_to_try_again(web: AsyncClient) -> None:
    for _ in range(30):
        await post_signup(web, email="ana@example.com")
        web.cookies.clear()
    r = await post_signup(web, email="ana@example.com")
    assert (r.status_code, r.headers["Retry-After"]) == (429, "3600")
    assert "Too many attempts" in r.text
    assert "Try again in 60 minutes." in r.text
    assert field(r.text, "name")["value"] == "Ana Souza"
    assert COOKIE not in web.cookies
