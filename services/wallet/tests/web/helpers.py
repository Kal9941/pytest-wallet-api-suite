"""What a browser does, in short."""

import re
from html.parser import HTMLParser

from httpx import AsyncClient, Response

from tests.factories import PASSWORD

COOKIE = "wallet_session"


async def post_login(web: AsyncClient, email: str, password: str = PASSWORD) -> Response:
    return await web.post("/login", data={"email": email, "password": password})


async def sign_in(web: AsyncClient, email: str) -> None:
    r = await post_login(web, email)
    assert (r.status_code, r.headers["location"]) == (303, "/"), r.text


def field(page: str, name: str) -> dict[str, str | None]:
    """The attributes of the input with this name, plus its error text under ``error``."""
    reader = _Inputs()
    reader.feed(page)
    found = dict(reader.inputs[name])
    notes = (found.get("aria-describedby") or "").split()
    found["error"] = next((reader.errors[n] for n in notes if n in reader.errors), None)
    return found


class _Inputs(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inputs: dict[str, dict[str, str | None]] = {}
        self.errors: dict[str, str] = {}
        self._error: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "input" and a.get("name"):
            self.inputs[a["name"] or ""] = a
        if a.get("class") == "field-error":
            self._error = a.get("id")

    def handle_data(self, data: str) -> None:
        if self._error:
            self.errors[self._error] = data.strip()

    def handle_endtag(self, tag: str) -> None:
        self._error = None


def alert_titles(page: str) -> list[str]:
    """The alerts the user sees; the hidden network-failure notice does not match."""
    return re.findall(r'role="alert" tabindex="-1">.*?<strong>(.*?)</strong>', page, re.DOTALL)


def cookie_of(web: AsyncClient) -> str:
    return f"{COOKIE}={web.cookies[COOKIE]}"
