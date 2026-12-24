"""Convert in two steps, and the pages in a currency. The price accepted is the price paid."""

import re
from datetime import timedelta
from types import SimpleNamespace

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import balances, convert, deposit, quote, transfer, user
from tests.fakes import FakeClock
from tests.web.helpers import alert_titles, field, sign_in
from wallet.api.errors import AppError, ConcurrentUpdate, IdempotencyInProgress
from wallet.services import fx
from wallet.web import fx as web_fx
from wallet.web.outcomes import ANSWER

pytestmark = pytest.mark.web

HTMX = {"HX-Request": "true"}
BALANCE = re.compile(r'data-testid="balance"[^>]*>([^<]+)<')


@pytest.fixture
async def ana(web: AsyncClient, client: AsyncClient) -> SimpleNamespace:
    """Signed in, with R$ 1.000,00 and US$ 50,00."""
    person = await user(client, name="Ana Souza")
    await deposit(client, person.token, 100_000)
    await deposit(client, person.token, 5_000, currency="USD")
    await sign_in(web, person.email)
    return person


def form(source: str = "BRL", target: str = "USD", amount: str = "100,00") -> dict[str, str]:
    return {"from_currency": source, "to_currency": target, "amount": amount}


async def review(web: AsyncClient, **fields: str) -> Response:
    return await web.post("/convert/review", data=form(**fields), headers=HTMX)


async def confirm(web: AsyncClient, dialog: Response, *, doubt: str = "") -> Response:
    data = {name: field(dialog.text, name)["value"] for name in ("quote_id", "idempotency_key")}
    return await web.post("/convert", data=data | {"doubt": doubt}, headers=HTMX)


async def made(owner_engine: AsyncEngine) -> int:
    async with owner_engine.connect() as c:
        return int((await c.execute(text("SELECT count(*) FROM conversions"))).scalar_one())


async def test_home_shows_one_currency_at_a_time(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    for query, shown, hidden in (
        ("", "R$ 1.000,00", "US$ 50,00"),
        ("?currency=USD", "US$ 50,00", "R$ 1.000,00"),
        ("?currency=EUR", "€ 0,00", "US$ 50,00"),
        ("?currency=nonsense", "R$ 1.000,00", "US$ 50,00"),
    ):
        page = (await web.get(f"/{query}")).text
        assert BALANCE.findall(page) == [shown]
        assert hidden not in page
        assert page.count('aria-current="true"') == 1


async def test_deposit_stays_in_the_chosen_currency(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    page = (await web.get("/?currency=EUR")).text
    assert "Amount (€)" in page
    key = field(page, "idempotency_key")["value"] or ""
    data = {"amount": "20,00", "currency": "EUR", "idempotency_key": key}
    r = await web.post("/deposits", data=data, headers=HTMX)
    assert "€ 20,00 added to your balance." in r.text
    assert BALANCE.findall(r.text) == ["€ 20,00"]
    assert field(r.text, "currency")["value"] == "EUR"
    assert (await balances(client, ana.token))["EUR"] == 2_000


async def test_deposit_in_an_unknown_currency_moves_nothing(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    before = await balances(client, ana.token)
    data = {"amount": "20,00", "currency": "JPY", "idempotency_key": "deposit-key-1"}
    assert (await web.post("/deposits", data=data, headers=HTMX)).status_code == 422
    assert await balances(client, ana.token) == before


async def test_load_older_stays_in_the_chosen_currency(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    for _ in range(10):
        await deposit(client, ana.token, 100, currency="USD")
        await deposit(client, ana.token, 100)
    page = (await web.get("/?currency=USD")).text
    link = re.search(r'hx-get="(/statement\?[^"]+)"', page)
    assert link is not None
    older = (await web.get(link[1].replace("&amp;", "&"), headers=HTMX)).text
    assert older.count('data-testid="statement-row"') == 1
    assert "+US$ 50,00" in older


async def test_activity_shows_what_a_conversion_was(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    held = (await quote(client, ana.token, 10_000)).json()["id"]
    assert (await convert(client, ana.token, held)).status_code == 201
    dollars, reais = (await web.get("/?currency=USD")).text, (await web.get("/")).text
    for shown in ("Converted from", "R$ 100,00", "+US$ 18,40", "US$ 1,00 = R$ 5,4321"):
        assert shown in dollars
    for shown in ("Converted to", "US$ 18,40", "\u2212R$ 100,00"):
        assert shown in reais


async def test_transfer_and_receipt_in_dollars(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    bia = await user(client, name="Bia Reis", alias="bia.reis")
    page = (await web.get("/transfer?currency=USD")).text
    assert "Available: US$ 50,00" in page
    data = {"to_key": "bia.reis", "amount": "12,00", "currency": "USD"}
    dialog = await web.post("/transfer/review", data=data, headers=HTMX)
    assert "US$ 12,00" in dialog.text
    assert field(dialog.text, "currency")["value"] == "USD"
    data["idempotency_key"] = field(dialog.text, "idempotency_key")["value"] or ""
    sent = await web.post("/transfer", data=data, headers=HTMX)
    receipt = (await web.get(sent.headers["hx-redirect"])).text
    assert "US$ 12,00" in receipt
    assert 'href="/?currency=USD"' in receipt
    assert (await balances(client, bia.token))["USD"] == 1_200


async def test_transfer_form_keeps_the_currency_after_a_refusal(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    data = {"to_key": "nobody", "amount": "0,00", "currency": "USD"}
    r = await web.post("/transfer/review", data=data, headers=HTMX)
    assert field(r.text, "amount")["error"] == "Enter an amount of at least US$ 0,01."
    assert re.search(r'<option value="USD"[^>]* selected', r.text)
    r = await web.post("/transfer/review", data=data | {"currency": "JPY"}, headers=HTMX)
    assert r.status_code == 422
    assert "Choose a currency." in r.text


async def test_convert_page_starts_from_the_chosen_currency(
    web: AsyncClient, ana: SimpleNamespace
) -> None:
    page = (await web.get("/convert")).text
    assert re.findall(r'<option value="(\w+)"[^>]* selected', page) == ["BRL", "USD"]
    assert "Available: R$ 1.000,00" in page
    assert "Demonstration rates, not market prices." in page
    page = (await web.get("/convert?currency=USD")).text
    assert re.findall(r'<option value="(\w+)"[^>]* selected', page) == ["USD", "BRL"]
    assert "Available: US$ 50,00" in page


async def test_review_shows_the_price_and_moves_nothing(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    before = await balances(client, ana.token)
    r = await review(web)
    assert (r.status_code, r.headers[ANSWER]) == (200, "1")
    for shown in ("<dialog", "US$ 18,40", "R$ 100,00", "US$ 1,00 = R$ 5,4321", "60 seconds"):
        assert shown in r.text
    assert await balances(client, ana.token) == before


async def test_confirming_converts_once_and_opens_the_new_balance(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace, owner_engine: AsyncEngine
) -> None:
    dialog = await review(web)
    for _ in range(2):  # a second press of the same button
        r = await confirm(web, dialog)
        assert (r.status_code, r.headers["hx-redirect"]) == (200, "/?currency=USD")
        assert r.headers[ANSWER] == "1"
    assert await made(owner_engine) == 1
    assert await balances(client, ana.token) == {"BRL": 90_000, "USD": 6_840, "EUR": 0}


async def test_an_expired_price_offers_a_new_one_and_converts_nothing(
    web: AsyncClient,
    client: AsyncClient,
    ana: SimpleNamespace,
    owner_engine: AsyncEngine,
    clock: FakeClock,
) -> None:
    old = await review(web)
    async with owner_engine.begin() as c:
        await c.execute(
            text("INSERT INTO fx_rates (currency, brl_micros, valid_from) VALUES ('USD', :r, :f)"),
            {"r": 5_483_000, "f": clock.now() + timedelta(seconds=30)},
        )
    clock.advance(seconds=60)
    new = await confirm(web, old)
    assert new.status_code == 422
    assert alert_titles(new.text) == ["That price expired"]
    assert "Nothing was converted." in new.text
    assert "US$ 18,23" in new.text
    assert await made(owner_engine) == 0
    for name in ("quote_id", "idempotency_key"):
        assert field(new.text, name)["value"] != field(old.text, name)["value"]
    assert (await confirm(web, new)).headers["hx-redirect"] == "/?currency=USD"
    assert (await balances(client, ana.token))["USD"] == 5_000 + 1_823


@pytest.mark.parametrize(
    ("fields", "name", "message"),
    [
        ({"amount": "10,5"}, "amount", "Use the format 1.234,56."),
        ({"amount": "0,00"}, "amount", "Enter an amount of at least R$ 0,01."),
        ({"amount": "1.000.000,01"}, "amount", "This amount is too large."),
        ({"amount": "0,05"}, "amount", "This is too little to convert."),
        ({"target": "BRL"}, None, "Choose another currency."),
        ({"source": "JPY"}, None, "Choose a currency."),
    ],
)
async def test_review_field_errors(
    web: AsyncClient,
    ana: SimpleNamespace,
    fields: dict[str, str],
    name: str | None,
    message: str,
) -> None:
    r = await review(web, **fields)
    assert (r.status_code, r.headers[ANSWER]) == (422, "1")
    assert r.headers["hx-retarget"] == "#convert"
    assert "<dialog" not in r.text
    assert message in r.text
    assert field(r.text, "amount")["value"] == form(**fields)["amount"]
    if name:
        assert field(r.text, name)["error"] == message


async def test_not_enough_money_returns_to_the_form(
    web: AsyncClient, ana: SimpleNamespace, owner_engine: AsyncEngine
) -> None:
    r = await confirm(web, await review(web, amount="1.000,01"))
    assert r.status_code == 422
    assert field(r.text, "amount")["error"] == "Your balance does not cover this conversion."
    assert field(r.text, "amount")["value"] == "1.000,01"
    assert await made(owner_engine) == 0


async def test_a_price_already_used_sends_to_the_activity(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace, owner_engine: AsyncEngine
) -> None:
    dialog = await review(web)
    held = field(dialog.text, "quote_id")["value"] or ""
    assert (await convert(client, ana.token, held)).status_code == 201
    r = await confirm(web, dialog)
    assert alert_titles(r.text) == ["Check your activity first"]
    assert await made(owner_engine) == 1


@pytest.mark.parametrize("quote_id", ["", "nonsense", "0" * 32])
async def test_a_missing_price_moves_nothing(
    web: AsyncClient, ana: SimpleNamespace, owner_engine: AsyncEngine, quote_id: str
) -> None:
    data = {"quote_id": quote_id, "idempotency_key": "convert-key-1"}
    r = await web.post("/convert", data=data, headers=HTMX)
    assert (r.status_code, r.headers[ANSWER]) == (422, "1")
    assert alert_titles(r.text) == ["This price expired"]
    assert await made(owner_engine) == 0


async def test_someone_elses_price_is_a_missing_one(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    eve = await user(client)
    held = (await quote(client, eve.token, 77_700)).json()["id"]
    data = {"quote_id": held, "idempotency_key": "convert-key-1"}
    r = await web.post("/convert", data=data, headers=HTMX)
    assert alert_titles(r.text) == ["This price expired"]
    assert "777,00" not in r.text


async def test_a_crash_never_says_not_converted(
    web: AsyncClient, ana: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError("secret detail")

    dialog = await review(web)
    with monkeypatch.context() as m:
        m.setattr(fx, "convert", broken)
        r = await confirm(web, dialog)
    assert (r.status_code, r.headers[ANSWER]) == (500, "1")
    assert alert_titles(r.text) == ["We could not confirm this conversion"]
    assert "Nothing was converted" not in r.text
    assert "secret detail" not in r.text
    assert "Check again" in r.text
    for name in ("quote_id", "idempotency_key"):
        assert field(r.text, name)["value"] == field(dialog.text, name)["value"]
    assert "hx-redirect" in (await confirm(web, r)).headers


@pytest.mark.parametrize(
    ("error", "title", "action"),
    [
        (ConcurrentUpdate, "Not converted yet", "Try again"),
        (IdempotencyInProgress, "Still processing", "Check again"),
    ],
)
async def test_a_passing_refusal_keeps_the_key(
    web: AsyncClient,
    ana: SimpleNamespace,
    owner_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
    error: type[AppError],
    title: str,
    action: str,
) -> None:
    async def refuse(*_: object, **__: object) -> None:
        raise error

    dialog = await review(web)
    with monkeypatch.context() as m:
        m.setattr(web_fx, "run_conversion", refuse)
        r = await confirm(web, dialog)
    assert (r.status_code, r.headers[ANSWER]) == (409, "1")
    assert alert_titles(r.text) == [title]
    assert action in r.text
    assert ("data-uncertain" in r.text) == (action == "Check again")
    assert await made(owner_engine) == 0
    for _ in range(2):
        assert "hx-redirect" in (await confirm(web, r)).headers
    assert await made(owner_engine) == 1


@pytest.mark.parametrize("key", ["", "x", "a" * 65])
async def test_malformed_key_converts_nothing(
    web: AsyncClient, ana: SimpleNamespace, owner_engine: AsyncEngine, key: str
) -> None:
    held = field((await review(web)).text, "quote_id")["value"] or ""
    data = {"quote_id": held, "idempotency_key": key}
    r = await web.post("/convert", data=data, headers=HTMX)
    assert r.status_code == 422
    assert field(r.text, "amount")["value"] == "100,00"
    assert await made(owner_engine) == 0


async def test_an_expired_price_with_no_quotes_left_returns_to_the_form(
    web: AsyncClient,
    client: AsyncClient,
    ana: SimpleNamespace,
    owner_engine: AsyncEngine,
    clock: FakeClock,
) -> None:
    old = await review(web)
    clock.advance(seconds=60)  # the quote is over, and a new window of 30 begins
    for _ in range(30):
        assert (await quote(client, ana.token, 100)).status_code == 201
    r = await confirm(web, old)
    assert (r.status_code, r.headers["retry-after"]) == (429, "60")
    assert alert_titles(r.text) == ["Too many attempts"]
    assert field(r.text, "amount")["value"] == "100,00"
    assert await made(owner_engine) == 0


async def test_too_many_prices_say_when_to_come_back(
    web: AsyncClient, ana: SimpleNamespace
) -> None:
    for _ in range(30):
        assert (await review(web)).status_code == 200
    r = await review(web)
    assert (r.status_code, r.headers["retry-after"]) == (429, "60")
    assert alert_titles(r.text) == ["Too many attempts"]


async def test_convert_needs_a_session(web: AsyncClient) -> None:
    r = await web.get("/convert")
    assert (r.status_code, r.headers["location"]) == (303, "/login")


async def test_received_dollars_are_seen_by_the_receiver(
    web: AsyncClient, client: AsyncClient, ana: SimpleNamespace
) -> None:
    bia = await user(client, name="Bia Reis")
    await transfer(client, ana.token, bia.email, 1_200, "Museum", currency="USD")
    await sign_in(web, bia.email)
    page = (await web.get("/?currency=USD")).text
    assert "+US$ 12,00" in page
    assert "Museum" in page
