"""Load older: the next page of the statement, stable while new entries arrive."""

import re

import pytest
from httpx import AsyncClient

from tests.factories import deposit, user
from tests.web.helpers import sign_in

pytestmark = pytest.mark.web

AMOUNT = re.compile(r"\+R\$ (\d+),00")
MORE = re.compile(r'hx-get="(/statement\?cursor=[^"]+)"')


async def test_load_older_is_stable_under_inserts(web: AsyncClient, client: AsyncClient) -> None:
    ana = await user(client)
    for reais in range(1, 26):
        await deposit(client, ana.token, reais * 100)
    await sign_in(web, ana.email)
    page = (await web.get("/")).text
    assert AMOUNT.findall(page) == [str(n) for n in range(25, 15, -1)]
    for _ in range(3):
        await deposit(client, ana.token, 99_900)

    seen: list[str] = []
    for expected_rows in (10, 5):
        link = MORE.search(page)
        assert link is not None
        r = await web.get(link[1], headers={"HX-Request": "true"})
        assert r.status_code == 200
        page = r.text
        assert "<html" not in page
        assert page.count('data-testid="statement-row"') == expected_rows
        seen += AMOUNT.findall(page)
    assert seen == [str(n) for n in range(15, 0, -1)]
    assert MORE.search(page) is None


async def test_short_statement_has_no_button(web: AsyncClient, client: AsyncClient) -> None:
    ana = await user(client)
    for _ in range(10):
        await deposit(client, ana.token, 100)
    await sign_in(web, ana.email)
    assert MORE.search((await web.get("/")).text) is None


@pytest.mark.parametrize("cursor", ["garbage", "a" * 201])
async def test_bad_cursor_is_an_error_not_a_crash(
    web: AsyncClient, client: AsyncClient, cursor: str
) -> None:
    await sign_in(web, (await user(client)).email)
    r = await web.get("/statement", params={"cursor": cursor}, headers={"HX-Request": "true"})
    assert r.status_code == 422
    assert "<html" not in r.text
    assert "We could not load older activity" in r.text
