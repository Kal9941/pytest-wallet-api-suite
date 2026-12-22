"""What a browser does, in short."""

from httpx import AsyncClient, Response

from tests.factories import PASSWORD

COOKIE = "wallet_session"


async def post_login(web: AsyncClient, email: str, password: str = PASSWORD) -> Response:
    return await web.post("/login", data={"email": email, "password": password})


async def sign_in(web: AsyncClient, email: str) -> None:
    r = await post_login(web, email)
    assert (r.status_code, r.headers["location"]) == (303, "/"), r.text
