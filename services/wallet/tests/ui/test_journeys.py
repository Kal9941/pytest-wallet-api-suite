"""What a person comes to do, from the first page to the money."""

import httpx
import pytest
from playwright.sync_api import Browser, Page, expect

from tests.factories import PASSWORD
from tests.ui.conftest import MakePerson, deposit, signed_in
from tests.ui.helpers import expect_receipt, open_review

pytestmark = pytest.mark.ui


def test_new_user_reaches_a_receipt(
    page: Page, browser: Browser, base_url: str, person: MakePerson
) -> None:
    bia = person("Bia Reis", alias="bia.reis")
    page.goto("/signup")
    page.get_by_label("Name").fill("Ana Souza")
    page.get_by_label("Email").fill("ana@example.com")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Ana, your balance")).to_be_visible()

    page.get_by_label("Amount (R$)").fill("100,00")
    page.get_by_role("button", name="Deposit").click()
    expect(page.get_by_test_id("balance")).to_have_text("R$ 100,00")
    expect(page.get_by_test_id("statement-row")).to_have_count(1)

    page.get_by_role("navigation").get_by_role("link", name="Transfer").click()
    open_review(page, to="bia.reis", amount="40,00", description="Lunch")
    expect(page.get_by_role("dialog")).to_contain_text("Bia Reis")
    page.get_by_role("button", name="Send now").click()
    expect_receipt(page, "R$ 40,00")
    page.get_by_role("link", name="Back to home").click()
    expect(page.get_by_test_id("balance")).to_have_text("R$ 60,00")

    with browser.new_context(base_url=base_url) as other:
        hers = other.new_page()
        signed_in(hers, bia)
        expect(hers.get_by_test_id("statement-row")).to_contain_text("+R$ 40,00")
        hers.get_by_role("link", name="Receipt").click()
        expect(hers.get_by_role("heading", name="Received from Ana Souza")).to_be_visible()


def test_load_older(page: Page, person: MakePerson, api: httpx.Client) -> None:
    ana = person()
    for reais in range(1, 13):
        deposit(api, ana, reais * 100)
    signed_in(page, ana)
    rows = page.get_by_test_id("statement-row")
    expect(rows).to_have_count(10)
    page.get_by_role("button", name="Load older").click()
    expect(rows).to_have_count(12)
    expect(rows.last).to_contain_text("+R$ 1,00")
    expect(page.get_by_role("button", name="Load older")).to_have_count(0)


def test_load_older_moves_the_focus_to_the_first_new_row(
    page: Page, person: MakePerson, api: httpx.Client
) -> None:
    ana = person()
    for reais in range(1, 13):
        deposit(api, ana, reais * 100)
    signed_in(page, ana)
    page.get_by_role("button", name="Load older").press("Enter")
    expect(page.get_by_test_id("statement-row").nth(10)).to_be_focused()


def test_deposit_moves_the_focus_to_its_result(page: Page, person: MakePerson) -> None:
    signed_in(page, person())
    page.get_by_label("Amount (R$)").fill("100,00")
    page.get_by_role("button", name="Deposit").press("Enter")
    expect(page.get_by_role("status")).to_have_text("R$ 100,00 added to your balance.")
    expect(page.get_by_role("status")).to_be_focused()


def test_quick_value_fills_the_deposit(page: Page, person: MakePerson) -> None:
    signed_in(page, person())
    page.get_by_role("button", name="100", exact=True).click()
    expect(page.get_by_label("Amount (R$)")).to_have_value("100,00")
    expect(page.get_by_test_id("balance")).to_have_text("R$ 0,00")  # filled, not sent
