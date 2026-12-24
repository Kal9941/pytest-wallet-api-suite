"""Converting in a browser: one price, one conversion, and the truth when an answer is lost."""

from collections.abc import Callable

import pytest
from playwright.sync_api import Page, Route, expect
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.ui.conftest import MakePerson, signed_in
from tests.ui.helpers import expect_receipt, open_price
from tests.ui.server import LiveServer

pytestmark = pytest.mark.ui

Count = Callable[[], int]


@pytest.fixture
def conversions(live: LiveServer, owner: AsyncEngine) -> Count:
    """How many conversions the database really holds."""

    async def count() -> int:
        async with owner.connect() as c:
            return int((await c.execute(text("SELECT count(*) FROM conversions"))).scalar_one())

    return lambda: live.run(count())


@pytest.fixture
def ready(page: Page, person: MakePerson) -> Page:
    """Ana has R$ 250,00 and is looking at the price of R$ 100,00 in dollars."""
    person("Bia Reis", alias="bia.reis")
    signed_in(page, person(balance_cents=25_000))
    open_price(page, amount="100,00")
    return page


def test_convert_and_pay_in_dollars(ready: Page, conversions: Count) -> None:
    expect(ready.get_by_role("dialog")).to_contain_text("US$ 18,40")
    ready.get_by_role("button", name="Convert now").click()
    expect(ready.get_by_test_id("balance")).to_have_text("US$ 18,40")
    expect(ready.get_by_test_id("statement-row")).to_contain_text("Converted from R$ 100,00")
    assert conversions() == 1

    ready.get_by_test_id("home-transfer").click()
    expect(ready.get_by_label("Currency")).to_have_value("USD")
    expect(ready.get_by_text("Available: US$ 18,40")).to_be_visible()
    ready.get_by_label("Amount").fill("12,00")
    ready.get_by_label("To (email or alias)").fill("bia.reis")
    ready.get_by_role("button", name="Review").click()
    ready.get_by_role("button", name="Send now").click()
    expect_receipt(ready, "US$ 12,00")
    ready.get_by_role("link", name="Back to home").click()
    expect(ready.get_by_test_id("balance")).to_have_text("US$ 6,40")


def test_choosing_a_currency_updates_the_form(page: Page, person: MakePerson) -> None:
    signed_in(page, person(balance_cents=25_000))
    for path, label in (("/transfer", "Currency"), ("/convert", "From")):
        page.goto(path)
        expect(page.get_by_text("Available: R$ 250,00")).to_be_visible()
        page.get_by_label(label, exact=True).select_option("EUR")
        expect(page.get_by_text("Available: € 0,00")).to_be_visible()
        expect(page.locator("[data-symbol]:not(option)")).to_have_text("€")


def test_double_click_converts_once(ready: Page, conversions: Count) -> None:
    ready.get_by_role("button", name="Convert now").dblclick()
    expect(ready.get_by_test_id("balance")).to_have_text("US$ 18,40")
    assert conversions() == 1


def test_lost_answer_is_never_reported_as_not_converted(ready: Page, conversions: Count) -> None:
    def lose_the_answer(route: Route) -> None:
        route.fetch()  # the server does receive it, and converts
        route.abort()

    ready.route("**/convert", lose_the_answer)
    ready.get_by_role("button", name="Convert now").click()
    alert = ready.get_by_role("alert")
    expect(alert).to_contain_text("We could not confirm this conversion")
    expect(alert).to_be_focused()
    expect(ready.get_by_role("dialog").get_by_text("Nothing was converted")).to_have_count(0)
    ready.unroute("**/convert")
    ready.get_by_role("button", name="Check again").click()
    expect(ready.get_by_test_id("balance")).to_have_text("US$ 18,40")
    assert conversions() == 1


def test_leaving_a_doubt_shows_the_activity_of_the_new_currency(ready: Page) -> None:
    def lose_the_answer(route: Route) -> None:
        route.fetch()
        route.abort()

    ready.route("**/convert", lose_the_answer)
    ready.get_by_role("button", name="Convert now").click()
    expect(ready.get_by_role("alert")).to_be_visible()
    ready.keyboard.press("Escape")
    expect(ready.get_by_test_id("balance")).to_have_text("US$ 18,40")


def test_expired_price_must_be_accepted_again(
    ready: Page, conversions: Count, pass_time: Callable[[float], None]
) -> None:
    pass_time(61)
    ready.get_by_role("button", name="Convert now").click()
    alert = ready.get_by_role("alert")
    expect(alert).to_contain_text("That price expired")
    expect(alert).to_be_focused()
    assert conversions() == 0
    ready.get_by_role("button", name="Convert at this price").click()
    expect(ready.get_by_test_id("balance")).to_have_text("US$ 18,40")
    assert conversions() == 1


def test_convert_by_keyboard(page: Page, person: MakePerson, conversions: Count) -> None:
    signed_in(page, person(balance_cents=25_000))
    page.goto("/convert")
    page.get_by_label("Amount").fill("100,00")
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    expect(page.get_by_role("button", name="See the price")).to_be_focused()
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Convert now").focus()
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("balance")).to_have_text("US$ 18,40")
    assert conversions() == 1


@pytest.mark.parametrize("path", ["/transfer", "/convert"])
def test_back_never_shows_another_currency_beside_the_amount(
    page: Page, person: MakePerson, path: str
) -> None:
    """The browser may restore the choice without telling the page."""
    signed_in(page, person(balance_cents=25_000))
    page.goto(path)
    pays = page.locator("[data-pays]")
    pays.select_option("EUR")
    page.goto("/")
    page.go_back()
    expect(page.get_by_text("Available:")).to_be_visible()
    symbol, available = {"EUR": ("€", "€ 0,00"), "BRL": ("R$", "R$ 250,00")}[pays.input_value()]
    expect(page.locator("span[data-symbol]")).to_have_text(symbol)
    expect(page.get_by_text("Available:")).to_have_text(f"Available: {available}")


def test_expired_price_is_announced_after_a_corrected_error(
    page: Page, person: MakePerson, pass_time: Callable[[float], None]
) -> None:
    """The field that was wrong is still marked, but it is behind the dialog."""
    signed_in(page, person(balance_cents=25_000))
    page.goto("/convert")
    page.get_by_label("Amount").fill("10,5")
    page.get_by_role("button", name="See the price").click()
    expect(page.get_by_text("Use the format 1.234,56.")).to_be_visible()
    page.get_by_label("Amount").fill("100,00")
    page.get_by_role("button", name="See the price").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    pass_time(61)
    page.get_by_role("button", name="Convert now").click()
    expect(page.get_by_role("alert")).to_contain_text("That price expired")
    expect(page.get_by_role("alert")).to_be_focused()
