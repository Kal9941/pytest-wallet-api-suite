"""Browser tests: a live server, people with money, and evidence when something fails.

Run in a process of their own (see the README): Playwright's sync API cannot share the event
loop that the rest of the suite keeps open for the whole session.
"""

from collections.abc import Callable, Iterator
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import allure
import httpx
import pytest
from playwright.sync_api import Page
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from tests.conftest import clean
from tests.factories import PASSWORD
from tests.fakes import FakeAntifraud, FakeClock
from tests.ui.server import LiveServer
from tests.ui.visual import UPDATE
from wallet.core.config import Settings
from wallet.main import create_app

Person = SimpleNamespace
MakePerson = Callable[..., Person]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--browser-image",
        action="store_true",
        help="use the browser of the pinned Playwright image, for comparable pictures",
    )
    parser.addoption(
        UPDATE, action="store_true", help="write the visual baselines instead of comparing"
    )


@pytest.fixture(scope="session")
def connect_options(pytestconfig: pytest.Config) -> Iterator[dict[str, Any] | None]:
    """With ``--browser-image``, the browser runs in a container and reaches the live server
    through the test's own connection, so it works the same on Windows and Linux."""
    if not pytestconfig.getoption("--browser-image"):
        yield None
        return
    playwright = version("playwright")  # the client and the server must be the same version
    serve = (
        f"pip install -q --break-system-packages playwright=={playwright}"
        " && playwright run-server --port 3000 --host 0.0.0.0"
    )
    image = f"mcr.microsoft.com/playwright/python:v{playwright}-noble"
    container = (
        DockerContainer(image)
        .with_command(["sh", "-c", serve])
        .with_exposed_ports(3000)
        .waiting_for(LogMessageWaitStrategy("Listening on").with_startup_timeout(120))
    )
    with container:
        address = f"{container.get_container_host_ip()}:{container.get_exposed_port(3000)}"
        yield {"endpoint": f"ws://{address}/", "expose_network": "<loopback>"}


@pytest.fixture(scope="session")
def live(settings: Settings) -> Iterator[LiveServer]:
    # Plain HTTP on localhost: WebKit drops Secure cookies there.
    plain = settings.model_copy(update={"session_cookie_secure": False})
    with LiveServer(create_app(plain, antifraud=FakeAntifraud())) as server:
        yield server


@pytest.fixture(scope="session")
def base_url(live: LiveServer) -> str:
    return live.url


@pytest.fixture(scope="session")
def owner(live: LiveServer, settings: Settings) -> Iterator[AsyncEngine]:
    engine = create_async_engine(settings.migrations_database_url)
    yield engine
    live.run(engine.dispose())


@pytest.fixture(autouse=True)
def _clean_ui(live: LiveServer, owner: AsyncEngine) -> Iterator[None]:
    yield

    async def truncate() -> None:
        async with owner.begin() as c:
            await clean(c)

    live.run(truncate())


@pytest.fixture(autouse=True)
def antifraud(live: LiveServer) -> FakeAntifraud:
    fake = FakeAntifraud()
    live.app.state.antifraud = fake
    return fake


@pytest.fixture
def pass_time(live: LiveServer) -> Iterator[Callable[[float], None]]:
    """Move the server's clock ahead, instead of waiting."""
    real = live.app.state.clock

    def advance(seconds: float) -> None:
        live.app.state.clock = FakeClock(real.now() + timedelta(seconds=seconds))

    yield advance
    live.app.state.clock = real


@pytest.fixture
def debits(live: LiveServer, owner: AsyncEngine) -> Callable[[], int]:
    """How many transfers the database really holds."""

    async def count() -> int:
        async with owner.connect() as c:
            return int((await c.execute(text("SELECT count(*) FROM transfers"))).scalar_one())

    return lambda: live.run(count())


@pytest.fixture
def api(live: LiveServer) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=live.url) as client:
        yield client


@pytest.fixture
def person(api: httpx.Client) -> MakePerson:
    """Create someone through the public API, with money if asked."""

    def create(
        name: str = "Ana Souza",
        *,
        balance_cents: int = 0,
        alias: str | None = None,
        email: str | None = None,
    ) -> Person:
        email = email or f"{uuid4().hex[:8]}@example.com"
        body = {"name": name, "email": email, "password": PASSWORD, "alias": alias}
        api.post("/v1/auth/signup", json=body).raise_for_status()
        login = api.post("/v1/auth/login", json={"email": email, "password": PASSWORD})
        made = Person(
            name=name,
            email=email,
            alias=alias,
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        )
        if balance_cents:
            deposit(api, made, balance_cents)
        return made

    return create


def deposit(api: httpx.Client, who: Person, cents: int, currency: str = "BRL") -> None:
    api.post(
        "/v1/wallet/deposits",
        json={"amount_cents": cents, "currency": currency},
        headers=who.headers | {"Idempotency-Key": uuid4().hex},
    ).raise_for_status()


def signed_in(page: Page, who: Person) -> None:
    page.goto("/login")
    page.get_by_label("Email").fill(who.email)
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    page.get_by_test_id("balance").wait_for()


@pytest.fixture
def output_path(output_path: str) -> Iterator[str]:
    """pytest-playwright's folder for this test. It ends after the recorder that writes the trace
    and the screenshot of a failure, so this is where they can be attached to the report."""
    yield output_path
    kinds = {".png": allure.attachment_type.PNG, ".zip": "application/zip"}
    for file in sorted(Path(output_path).glob("**/*")):
        if file.suffix in kinds:
            allure.attach.file(str(file), name=file.name, attachment_type=kinds[file.suffix])  # type: ignore[no-untyped-call]
