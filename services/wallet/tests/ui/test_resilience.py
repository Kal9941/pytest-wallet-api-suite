"""Impatient users, lost answers and outages: the money moves once, and the page says so."""

from collections.abc import Callable

import pytest
from playwright.sync_api import Page, Route, expect

from tests.contract.answers import APPROVED
from tests.fakes import FakeAntifraud
from tests.ui.conftest import MakePerson, signed_in
from tests.ui.helpers import expect_receipt, open_review
from wallet.api.errors import AntifraudUnavailable

pytestmark = pytest.mark.ui

Count = Callable[[], int]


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
    ready.get_by_role("button", name="Send now").click()
    first = expect_receipt(ready, "R$ 40,00")
    ready.go_back()
    send = ready.get_by_role("button", name="Send now")
    if send.is_visible():
        send.click()
        assert expect_receipt(ready, "R$ 40,00") == first
    else:
        expect(ready.get_by_role("heading", name="Send money")).to_be_visible()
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
    ready.get_by_label("Amount").fill("100,01")
    ready.get_by_role("button", name="Review").click()
    ready.get_by_role("button", name="Send now").click()
    expect(ready.get_by_text("Your balance does not cover this transfer.")).to_be_visible()
    expect(ready.get_by_role("dialog")).to_have_count(0)
    expect(ready.get_by_label("Amount")).to_be_focused()
    expect(ready.get_by_label("Amount")).to_have_value("100,01")
    expect(ready.get_by_label("To (email or alias)")).to_have_value("bia.reis")
