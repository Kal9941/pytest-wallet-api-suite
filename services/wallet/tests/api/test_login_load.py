"""Many people logging in at once must not stop the others."""

import asyncio
import threading
from collections.abc import Iterator

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import PASSWORD, bearer, signup, unique_email, user
from wallet.services import auth

pytestmark = pytest.mark.api

BURST = 20  # more than the 15 database connections of the app


class HeldCheck:
    """A password check that takes as long as the test wants."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def __call__(self, plain: str, hashed: str) -> bool:
        self.started.set()
        self.release.wait(10)
        return True


@pytest.fixture
def check(monkeypatch: pytest.MonkeyPatch) -> Iterator[HeldCheck]:
    held = HeldCheck()
    yield held
    held.release.set()


async def test_a_login_does_not_block_other_requests(
    client: AsyncClient, check: HeldCheck, monkeypatch: pytest.MonkeyPatch
) -> None:
    ana = await user(client)
    monkeypatch.setattr(auth, "verify_password", check)
    body = {"email": ana.email, "password": PASSWORD}
    login = asyncio.create_task(client.post("/v1/auth/login", json=body))
    assert await asyncio.to_thread(check.started.wait, 5)
    r = await asyncio.wait_for(client.get("/v1/wallet", headers=bearer(ana.token)), 5)
    assert r.status_code == 200
    assert not login.done()
    check.release.set()
    assert (await login).status_code == 200


@pytest.mark.parametrize("known", [True, False])
async def test_waiting_logins_hold_no_connection(
    client: AsyncClient,
    owner_engine: AsyncEngine,
    check: HeldCheck,
    monkeypatch: pytest.MonkeyPatch,
    known: bool,
) -> None:
    ana = await user(client)
    emails = [unique_email() for _ in range(BURST)]
    if known:
        for email in emails:
            await signup(client, email=email)
    monkeypatch.setattr(auth, "verify_password", check)
    logins = [
        asyncio.create_task(
            client.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
        )
        for email in emails
    ]

    async def counted() -> int:
        async with owner_engine.connect() as c:
            return int((await c.execute(text("SELECT count(*) FROM rate_limits"))).scalar_one())

    async with asyncio.timeout(5):  # each login is counted just before it asks for the check
        while await counted() < BURST:  # noqa: ASYNC110  # the count lives in the database
            await asyncio.sleep(0.02)
    r = await asyncio.wait_for(client.get("/v1/wallet", headers=bearer(ana.token)), 5)
    assert r.status_code == 200
    assert not any(login.done() for login in logins)
    check.release.set()
    answers = {r.status_code for r in await asyncio.gather(*logins)}
    assert answers == {200 if known else 401}
