"""Impatient users, lost answers and outages: the money moves once, and the page says so."""

import asyncio
import re
import threading
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from playwright.sync_api import Page, Route, expect

from tests.contract.answers import APPROVED
from tests.fakes import FakeAntifraud
from tests.ui.conftest import MakePerson, deposit, signed_in
from tests.ui.helpers import expect_receipt, open_review
from wallet.api.errors import AntifraudUnavailable
from wallet.clients.antifraud import Assessment, TransferFacts
from wallet.services import auth
from wallet.services.statement import statement_page
from wallet.web import home

pytestmark = pytest.mark.ui

Count = Callable[[], int]

OLD_FORM = """() =>
  new URLSearchParams(new FormData(document.querySelector("dialog form"))).toString()"""
RESEND = """async (body) => {
  const headers = {"HX-Request": "true", "Content-Type": "application/x-www-form-urlencoded"};
  return (await fetch("/transfer", {method: "POST", headers, body})).headers.get("HX-Redirect");
}"""


@pytest.fixture
def ready(page: Page, person: MakePerson) -> Page:
    """Ana has R$ 100,00 and is looking at the review of R$ 40,00 for Bia."""
    person("Bia Reis", alias="bia.reis")
    signed_in(page, person(balance_cents=10_000))
    open_review(page, to="bia.reis", amount="40,00")
    return page


def test_double_click_pays_once(ready: Page, debits: Count) -> None:
    ready.get_by_role("button", name="Send now").dblclick()
    expect_receipt(ready, "R$ 40,00")
    assert debits() == 1


def test_going_back_and_sending_again_pays_once(ready: Page, debits: Count) -> None:
    old = ready.evaluate(OLD_FORM)
    ready.get_by_role("button", name="Send now").click()
    first = expect_receipt(ready, "R$ 40,00")
    ready.go_back()
    # Today's browsers reopen an empty form. The old dialog, sent again, is this same request.
    expect(ready.get_by_role("heading", name="Send money")).to_be_visible()
    expect(ready.get_by_role("dialog")).to_have_count(0)
    assert ready.evaluate(RESEND, old).endswith(f"/receipts/{first}")
    assert debits() == 1


def test_outage_then_try_again_pays_once(
    ready: Page, antifraud: FakeAntifraud, debits: Count
) -> None:
    antifraud.answer = AntifraudUnavailable()
    ready.get_by_role("button", name="Send now").click()
    alert = ready.get_by_role("alert")
    expect(alert).to_contain_text("Not sent yet")
    expect(alert).to_contain_text("No money left your account.")
    assert debits() == 0
    antifraud.answer = APPROVED
    ready.get_by_role("button", name="Try again").click()
    expect_receipt(ready, "R$ 40,00")
    assert debits() == 1


def test_lost_answer_is_never_reported_as_not_sent(ready: Page, debits: Count) -> None:
    def lose_the_answer(route: Route) -> None:
        route.fetch()  # the server does receive it, and pays
        route.abort()

    ready.route("**/transfer", lose_the_answer)
    ready.get_by_role("button", name="Send now").click()
    alert = ready.get_by_role("alert")
    expect(alert).to_contain_text("We could not confirm this transfer")
    expect(alert).to_be_focused()
    expect(ready.get_by_text("Not sent")).to_have_count(0)
    assert debits() == 1
    ready.unroute("**/transfer")
    ready.get_by_role("button", name="Check again").click()
    expect_receipt(ready, "R$ 40,00")
    assert debits() == 1


def test_leaving_a_doubt_shows_the_activity(ready: Page, debits: Count) -> None:
    """Back at the form, a new review would pay a second time."""

    def lose_the_answer(route: Route) -> None:
        route.fetch()
        route.abort()

    ready.route("**/transfer", lose_the_answer)
    ready.get_by_role("button", name="Send now").click()
    expect(ready.get_by_role("alert")).to_be_visible()
    ready.keyboard.press("Escape")
    expect(ready.get_by_test_id("balance")).to_have_text("R$ 60,00")
    expect(ready.get_by_test_id("statement-row").first).to_contain_text("Bia Reis")
    assert debits() == 1


@pytest.mark.parametrize("status", [502, 504, 500, 403, 200])
def test_an_answer_that_is_not_ours_keeps_the_doubt(
    ready: Page, debits: Count, status: int
) -> None:
    """A proxy answers for a server that has already paid."""

    def replace_the_answer(route: Route) -> None:
        route.fetch()
        route.fulfill(status=status, content_type="text/html", body="<h1>Gateway</h1>")

    ready.route("**/transfer", replace_the_answer)
    ready.get_by_role("button", name="Send now").click()
    expect(ready.get_by_role("alert")).to_contain_text("We could not confirm this transfer")
    expect(ready.get_by_text("Gateway")).to_have_count(0)
    ready.unroute("**/transfer")
    ready.get_by_role("button", name="Check again").click()
    expect_receipt(ready, "R$ 40,00")
    assert debits() == 1


def test_a_failure_before_the_transfer_code_keeps_the_doubt(
    ready: Page, debits: Count, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Paid, the answer lost, and then the server fails while reading the session."""

    async def broken(*_: object, **__: object) -> None:
        raise RuntimeError

    def lose_the_answer(route: Route) -> None:
        route.fetch()
        route.abort()

    ready.route("**/transfer", lose_the_answer)
    ready.get_by_role("button", name="Send now").click()
    expect(ready.get_by_role("alert")).to_be_visible()
    ready.unroute("**/transfer")
    with monkeypatch.context() as m:
        m.setattr(auth, "session_user", broken)
        with ready.expect_response("**/transfer") as answer:
            ready.get_by_role("button", name="Check again").click()
        assert answer.value.status == 500
        expect(ready.get_by_role("alert")).to_contain_text("We could not confirm this transfer")
        expect(ready.get_by_role("button", name="Check again")).to_be_enabled()
    ready.keyboard.press("Escape")
    expect(ready.get_by_test_id("balance")).to_have_text("R$ 60,00")
    assert debits() == 1


def test_escape_cannot_leave_a_payment_in_flight(
    ready: Page, antifraud: FakeAntifraud, debits: Count
) -> None:
    release = threading.Event()
    asked = threading.Event()
    assess = antifraud.assess

    async def slow(facts: TransferFacts) -> Assessment:
        asked.set()
        await asyncio.to_thread(release.wait, 10)
        return await assess(facts)

    antifraud.assess = slow  # type: ignore[method-assign]
    try:
        ready.get_by_role("button", name="Send now").click()
        assert asked.wait(10)
        for _ in range(6):
            ready.keyboard.press("Escape")
        expect(ready.get_by_role("dialog")).to_be_visible()
        expect(ready).to_have_url(re.compile("/transfer$"))
    finally:
        release.set()
    expect_receipt(ready, "R$ 40,00")
    assert debits() == 1


@pytest.mark.parametrize("failure", ["offline", "silence", "502", "500"])
def test_load_older_says_when_it_fails(
    page: Page,
    person: MakePerson,
    api: httpx.Client,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    ana = person()
    for _ in range(11):
        deposit(api, ana, 100)
    signed_in(page, ana)

    def fail(route: Route) -> None:
        if failure == "offline":
            route.abort()
        else:
            route.fulfill(status=int(failure), content_type="text/html", body="<h1>Gateway</h1>")

    async def slow(*args: Any, **kwargs: Any) -> Any:
        # Read first: a query after the wait could deadlock with the TRUNCATE of the cleanup.
        answer = await statement_page(*args, **kwargs)
        await asyncio.sleep(2)
        return answer

    if failure == "silence":
        # A server that is really slow: WebKit has no time limit for a request held by a route.
        monkeypatch.setattr(home, "statement_page", slow)
        page.evaluate("htmx.config.timeout = 500")
    else:
        page.route("**/statement?*", fail)
    page.get_by_role("button", name="Load older").click()
    alert = page.get_by_role("alert")
    expect(alert).to_contain_text("We could not load older activity")
    expect(alert).to_be_focused()
    expect(page.get_by_test_id("statement-row")).to_have_count(10)
    expect(page.get_by_text("Gateway")).to_have_count(0)


def test_back_after_logout_shows_nothing(page: Page, person: MakePerson) -> None:
    signed_in(page, person(balance_cents=12_345))
    expect(page.get_by_test_id("balance")).to_have_text("R$ 123,45")
    page.get_by_role("button", name="Log out").click()
    expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
    page.go_back()
    expect(page.get_by_role("heading", name="Welcome back")).to_be_visible()
    expect(page.get_by_text("R$ 123,45")).to_have_count(0)


def test_refusal_is_visible_and_focused(ready: Page) -> None:
    ready.get_by_role("button", name="Edit").click()
    # Closing gives the focus back to Review a moment later; typing before that would be lost.
    expect(ready.get_by_role("button", name="Review")).to_be_focused()
    ready.get_by_label("Amount").fill("100,01")
    ready.get_by_role("button", name="Review").click()
    ready.get_by_role("button", name="Send now").click()
    expect(ready.get_by_text("Your balance does not cover this transfer.")).to_be_visible()
    expect(ready.get_by_role("dialog")).to_have_count(0)
    expect(ready.get_by_label("Amount")).to_be_focused()
    expect(ready.get_by_label("Amount")).to_have_value("100,01")
    expect(ready.get_by_label("To (email or alias)")).to_have_value("bia.reis")
