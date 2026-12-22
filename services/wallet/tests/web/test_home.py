"""Home: balance, activity and keys of the signed-in user."""

import re

import pytest
from httpx import AsyncClient

from tests.factories import deposit, transfer, user
from tests.web.helpers import sign_in

pytestmark = pytest.mark.web


def rows(page: str) -> list[str]:
    return re.findall(r'<tr data-testid="statement-row">.*?</tr>', page, re.DOTALL)


async def test_home_shows_the_ledger(web: AsyncClient, client: AsyncClient) -> None:
    ana, bia = await user(client, name="Ana Souza"), await user(client, name="Bia Reis")
    await deposit(client, ana.token, 100_000)
    await deposit(client, bia.token, 5_000)
    sent = (await transfer(client, ana.token, bia.email, 15_050, "Concert tickets")).json()["id"]
    got = (await transfer(client, bia.token, ana.email, 2_000, "Taxi")).json()["id"]
    await sign_in(web, ana.email)
    page = (await web.get("/")).text
    assert re.search(r'data-testid="balance"[^>]*>R\$ 869,50<', page)
    received, paid, deposited = rows(page)
    for text in ("Bia Reis", "Taxi", "+R$ 20,00", f"/receipts/{got}"):
        assert text in received
    for text in ("Bia Reis", "Concert tickets", "\u2212R$ 150,50", f"/receipts/{sent}"):
        assert text in paid
    for text in ("Deposit", "+R$ 1.000,00"):
        assert text in deposited
    assert "/receipts/" not in deposited
    assert "No activity yet" not in page


async def test_home_escapes_untrusted_text(web: AsyncClient, client: AsyncClient) -> None:
    evil = "<script>alert(1)</script>"
    ana, bia = await user(client, name=evil), await user(client, name=evil)
    await deposit(client, bia.token, 1_000)
    await transfer(client, bia.token, ana.email, 500, evil)
    await sign_in(web, ana.email)
    page = (await web.get("/")).text
    assert evil not in page
    assert page.count("&lt;script&gt;alert(1)&lt;/script&gt;") >= 3


async def test_home_shows_only_own_data(web: AsyncClient, client: AsyncClient) -> None:
    ana, other = await user(client), await user(client, name="Stranger")
    await deposit(client, other.token, 77_700)
    await sign_in(web, ana.email)
    page = (await web.get("/")).text
    assert "R$ 0,00" in page
    for text in ("Stranger", other.email, "777,00"):
        assert text not in page


@pytest.mark.parametrize("name", ["\x1c", "\x1d\x1e", "\x1f", "\u2003x", "Ana"])
async def test_no_name_can_break_the_home_page(
    web: AsyncClient, client: AsyncClient, name: str
) -> None:
    """Python splits on characters that the signup accepts: such a sender must not lock the
    receiver out of the home page, nor the owner of the name."""
    sender = await user(client, name=name)
    victim = await user(client)
    await deposit(client, sender.token, 100)
    await transfer(client, sender.token, victim.email, 1)
    for person in (victim, sender):
        await sign_in(web, person.email)
        r = await web.get("/")
        assert r.status_code == 200
        assert "R$ 0,01" in r.text
