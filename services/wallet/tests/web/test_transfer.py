"""Transfer in two steps. Every outcome tells the user what happened to the money."""

import asyncio
import re
from types import SimpleNamespace

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.contract.answers import APPROVED, DENIED_NEW_ACCOUNT
from tests.factories import balance, deposit, user
from tests.fakes import FakeAntifraud
from tests.web.helpers import alert_titles, cookie_of, field, sign_in
from wallet.api.errors import AntifraudUnavailable
from wallet.services import auth, transfers
from wallet.web.outcomes import ANSWER

pytestmark = pytest.mark.web

HTMX = {"HX-Request": "true"}
RECEIPT = re.compile(r"/receipts/[0-9a-f-]{36}")


@pytest.fixture
async def ana(web: AsyncClient, client: AsyncClient) -> SimpleNamespace:
    """Signed in, with R$ 1.000,00."""
    person = await user(client, name="Ana Souza")
    await deposit(client, person.token, 100_000)
    await sign_in(web, person.email)
    return person


@pytest.fixture
async def bia(client: AsyncClient) -> SimpleNamespace:
    return await user(client, name="Bia Reis", email="bia@example.com", alias="bia.reis")


def form(
    to_key: str = "bia.reis", amount: str = "150,50", description: str = "Tickets"
) -> dict[str, str]:
    return {"to_key": to_key, "amount": amount, "description": description}


async def review(web: AsyncClient, **fields: str) -> Response:
    return await web.post("/transfer/review", data=form(**fields), headers=HTMX)


async def send(web: AsyncClient, key: str, *, doubt: str = "", **fields: str) -> Response:
    data = form(**fields) | {"idempotency_key": key, "doubt": doubt}
    return await web.post("/transfer", data=data, headers=HTMX)


def key_in(r: Response) -> str:
    return field(r.text, "idempotency_key")["value"] or ""


async def debits(owner_engine: AsyncEngine) -> int:
    async with owner_engine.connect() as c:
        return int((await c.execute(text("SELECT count(*) FROM transfers"))).scalar_one())


async def test_form_shows_what_is_available(web: AsyncClient, ana: SimpleNamespace) -> None:
    r = await web.get("/transfer")
    assert r.status_code == 200
    assert "Available: R$ 1.000,00" in r.text


async def test_review_shows_who_receives(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace
) -> None:
    r = await review(web)
    assert r.status_code == 200
    assert "<dialog" in r.text
    for shown in ("Send to Bia Reis?", "b***@example.com", "R$ 150,50", "Tickets"):
        assert shown in r.text
    assert bia.email not in r.text
    assert re.fullmatch(r"[0-9a-f]{32}", key_in(r))
    assert key_in(await review(web)) != key_in(r)
    assert await balance(client, ana.token) == 100_000


@pytest.mark.parametrize(
    ("name", "value", "status", "message"),
    [
        ("to_key", "nobody", 404, "No account uses this key."),
        ("to_key", "", 422, "Enter an email or alias."),
        ("amount", "10,5", 422, "Use the format 1.234,56."),
        ("amount", "0,00", 422, "Enter an amount of at least R$ 0,01."),
        ("description", "x" * 141, 422, "Use up to 140 characters."),
    ],
)
async def test_review_field_errors(
    web: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    name: str,
    value: str,
    status: int,
    message: str,
) -> None:
    r = await review(web, **{name: value})
    assert r.status_code == status
    assert "<dialog" not in r.text
    for each, sent in (form() | {name: value}).items():
        shown = field(r.text, each)
        assert shown["value"] == sent
        assert shown["error"] == (message if each == name else None)


async def test_review_counts_as_a_key_lookup(
    web: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace
) -> None:
    for _ in range(30):
        assert (await review(web)).status_code == 200
    r = await review(web)
    assert (r.status_code, r.headers["retry-after"]) == (429, "60")
    assert alert_titles(r.text) == ["Too many attempts"]
    assert field(r.text, "amount")["value"] == "150,50"


async def test_send_pays_and_opens_the_receipt(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace
) -> None:
    r = await send(web, key_in(await review(web)))
    assert r.status_code == 200
    assert RECEIPT.fullmatch(r.headers["hx-redirect"])
    assert (await web.get(r.headers["hx-redirect"])).status_code == 200
    assert await balance(client, ana.token) == 84_950
    assert await balance(client, bia.token) == 15_050


async def test_blank_description_is_none(
    web: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace, owner_engine: AsyncEngine
) -> None:
    await send(web, key_in(await review(web)), description="  ")
    async with owner_engine.connect() as c:
        assert (await c.execute(text("SELECT description FROM transfers"))).scalar_one() is None


async def test_same_key_pays_once(
    web: AsyncClient,
    client: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    owner_engine: AsyncEngine,
) -> None:
    key = key_in(await review(web))
    first, again = await send(web, key), await send(web, key)
    assert first.headers["hx-redirect"] == again.headers["hx-redirect"]
    assert await debits(owner_engine) == 1

    key = key_in(await review(web))
    answers = await asyncio.gather(*(send(web, key) for _ in range(10)))
    receipts = {r.headers["hx-redirect"] for r in answers if "hx-redirect" in r.headers}
    assert len(receipts) == 1
    for r in answers:
        if "hx-redirect" not in r.headers:
            assert r.status_code == 409
            assert alert_titles(r.text) == ["Still processing"]
            assert key_in(r) == key
    assert await debits(owner_engine) == 2
    assert await balance(client, ana.token) == 100_000 - 2 * 15_050


async def test_refusals_return_to_the_form(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace
) -> None:
    async def refused(name: str, message: str, **fields: str) -> None:
        r = await send(web, key_in(await review(web, **fields)), **fields)
        assert r.status_code == 422
        assert r.headers["hx-retarget"] == "#transfer"
        assert "<dialog" not in r.text
        assert "idempotency_key" not in r.text
        assert field(r.text, name)["error"] == message
        for each, sent in form(**fields).items():
            assert field(r.text, each)["value"] == sent

    before = await balance(client, ana.token)
    await refused("to_key", "This key is yours. Choose who receives.", to_key=ana.email)
    await refused("amount", "Your balance does not cover this transfer.", amount="1.000,01")
    assert await balance(client, ana.token) == before


async def test_daily_limit_returns_to_the_form(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace
) -> None:
    await deposit(client, ana.token, 1_000_000)
    r = await send(web, key_in(await review(web, amount="5.000,01")), amount="5.000,01")
    assert r.status_code == 422
    assert field(r.text, "amount")["error"] == "This would pass your transfer limit for today."
    assert await balance(client, bia.token) == 0


async def test_denied_transfer_names_no_rule(
    web: AsyncClient,
    client: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    antifraud: FakeAntifraud,
) -> None:
    antifraud.answer = DENIED_NEW_ACCOUNT
    r = await send(web, key_in(await review(web)))
    assert r.status_code == 422
    assert alert_titles(r.text) == ["Transfer refused"]
    assert "No money left your account." in r.text
    assert "new_account" not in r.text
    assert "idempotency_key" not in r.text
    assert await balance(client, ana.token) == 100_000


async def test_outage_keeps_the_key_and_retry_pays_once(
    web: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    antifraud: FakeAntifraud,
    owner_engine: AsyncEngine,
) -> None:
    antifraud.answer = AntifraudUnavailable()
    key = key_in(await review(web))
    r = await send(web, key)
    assert r.status_code == 503
    assert alert_titles(r.text) == ["Not sent yet"]
    assert "Try again" in r.text
    assert key_in(r) == key
    for each, sent in form().items():
        assert field(r.text, each)["value"] == sent
    assert await debits(owner_engine) == 0

    antifraud.answer = APPROVED
    for _ in range(2):
        assert RECEIPT.fullmatch((await send(web, key_in(r))).headers["hx-redirect"])
    assert await debits(owner_engine) == 1


async def test_in_progress_keeps_the_key(
    web: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    antifraud: FakeAntifraud,
    owner_engine: AsyncEngine,
) -> None:
    antifraud.answer = AntifraudUnavailable()
    key = key_in(await review(web))
    started, finish = asyncio.Event(), asyncio.Event()

    async def slow(_: object) -> None:
        started.set()
        await finish.wait()
        raise AntifraudUnavailable

    antifraud.assess = slow  # type: ignore[assignment,method-assign]
    running = asyncio.create_task(send(web, key))
    await started.wait()
    r = await send(web, key)
    finish.set()
    await running
    assert r.status_code == 409
    assert alert_titles(r.text) == ["Still processing"]
    assert key_in(r) == key
    assert await debits(owner_engine) == 0


async def test_unexpected_failure_never_says_not_sent(
    web: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    key = key_in(await review(web))
    with monkeypatch.context() as m:
        m.setattr(transfers, "transfer", broken)
        r = await send(web, key)
    assert r.status_code == 500
    assert alert_titles(r.text) == ["We could not confirm this transfer"]
    assert "Not sent" not in r.text
    assert "secret detail" not in r.text
    assert key_in(r) == key
    assert "hx-redirect" in (await send(web, key)).headers


async def test_rate_limited_transfer_keeps_the_key(
    web: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace, owner_engine: AsyncEngine
) -> None:
    for _ in range(30):
        r = await review(web)
    key = key_in(r)
    r = await send(web, key)
    assert (r.status_code, r.headers["retry-after"]) == (429, "60")
    assert alert_titles(r.text) == ["Not sent yet"]
    assert "Try again in 1 minute." in r.text
    assert key_in(r) == key
    assert await debits(owner_engine) == 0


@pytest.mark.parametrize("key", ["", "x", "a" * 65])
async def test_malformed_key_moves_nothing(
    web: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    owner_engine: AsyncEngine,
    key: str,
) -> None:
    r = await send(web, key)
    assert r.status_code == 422
    assert field(r.text, "amount")["value"] == "150,50"
    assert await debits(owner_engine) == 0


async def test_session_lost_before_sending(
    web: AsyncClient,
    client: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    owner_engine: AsyncEngine,
) -> None:
    key = key_in(await review(web))
    await client.post("/logout", headers={"Origin": "http://test", "Cookie": cookie_of(web)})
    r = await send(web, key)
    assert r.headers["hx-redirect"] == "/login?ended=1"
    assert await debits(owner_engine) == 0


async def test_throttled_check_never_denies_a_payment(
    web: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace, owner_engine: AsyncEngine
) -> None:
    """The answer was lost and the user checks again and again. The limit is counted before the
    key is read, so a 429 knows nothing about the money."""
    key = key_in(await review(web))
    await send(web, key)
    while (r := await send(web, key, doubt="1")).status_code != 429:
        assert RECEIPT.fullmatch(r.headers["hx-redirect"])
    assert alert_titles(r.text) == ["We could not confirm this transfer"]
    assert "No money left" not in r.text
    assert "Try again in 1 minute." in r.text
    assert "data-uncertain" in r.text
    assert (key_in(r), field(r.text, "doubt")["value"]) == (key, "1")
    assert await debits(owner_engine) == 1


async def test_doubt_is_remembered_until_a_definite_answer(
    web: AsyncClient, ana: SimpleNamespace, bia: SimpleNamespace, antifraud: FakeAntifraud
) -> None:
    first = await review(web)
    assert field(first.text, "doubt")["value"] == ""
    antifraud.answer = RuntimeError("crash")
    crashed = await send(web, key_in(first))
    assert field(crashed.text, "doubt")["value"] == "1"
    antifraud.answer = AntifraudUnavailable()  # the key ran again: nothing was sent before
    refused = await send(web, key_in(first), doubt="1")
    assert alert_titles(refused.text) == ["Not sent yet"]
    assert field(refused.text, "doubt")["value"] == ""


async def test_only_deliberate_answers_are_marked(
    web: AsyncClient,
    ana: SimpleNamespace,
    bia: SimpleNamespace,
    antifraud: FakeAntifraud,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def sent(**fields: str) -> Response:
        return await send(web, key_in(await review(web)), **fields)

    assert ANSWER in (await sent()).headers
    assert ANSWER in (await sent(amount="1.000,01")).headers
    assert ANSWER in (await sent(amount="10,5")).headers
    antifraud.answer = AntifraudUnavailable()
    assert ANSWER in (await sent()).headers
    key = key_in(await review(web))

    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError

    monkeypatch.setattr(auth, "session_user", broken)
    r = await send(web, key)
    assert r.status_code == 500
    assert ANSWER not in r.headers
