"""Small screens, long texts, and a clean console on every page."""

import pytest
from playwright.sync_api import ConsoleMessage, Page, expect

from tests.ui.conftest import MakePerson, signed_in
from tests.ui.helpers import expect_receipt, open_review

pytestmark = pytest.mark.ui

FITS = "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"


def test_phone_journey(page: Page, person: MakePerson) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    person("Bia Reis", alias="bia.reis")
    signed_in(page, person())
    page.get_by_role("button", name="100", exact=True).click()
    page.get_by_role("button", name="Deposit").click()
    expect(page.get_by_test_id("balance")).to_have_text("R$ 100,00")
    open_review(page, to="bia.reis", amount="40,00")
    page.get_by_role("button", name="Send now").click()
    expect_receipt(page, "R$ 40,00")


def test_long_text_does_not_widen_the_page(page: Page, person: MakePerson) -> None:
    page.set_viewport_size({"width": 360, "height": 740})
    person("B" * 80, alias="b" * 30)
    signed_in(page, person("A" * 80, balance_cents=1_000_000))
    assert page.evaluate(FITS)
    open_review(page, to="b" * 30, amount="4.999,99", description="d" * 140)
    assert page.evaluate(FITS)
    page.get_by_role("button", name="Send now").click()
    expect_receipt(page, "R$ 4.999,99")
    assert page.evaluate(FITS)
    page.goto("/")
    expect(page.get_by_test_id("statement-row")).to_have_count(2)
    assert page.evaluate(FITS)
    for path in ("/transfer", "/convert", "/receipts/none"):
        page.goto(path)
        assert page.evaluate(FITS)
    page.goto("/")
    page.get_by_role("button", name="Log out").click()
    for path in ("/login", "/signup"):
        page.goto(path)
        assert page.evaluate(FITS)


def test_no_console_errors(page: Page, person: MakePerson) -> None:
    problems: list[str] = []

    def note(message: ConsoleMessage) -> None:
        if message.type in ("error", "warning"):
            problems.append(message.text)

    page.on("console", note)
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.goto("/signup")
    person("Bia Reis", alias="bia.reis")
    signed_in(page, person(balance_cents=10_000))
    open_review(page, to="bia.reis", amount="40,00")
    page.get_by_role("button", name="Send now").click()
    expect_receipt(page, "R$ 40,00")
    assert problems == []


@pytest.mark.parametrize("width", [360, 390])
def test_header_keeps_log_out_beside_the_logo(page: Page, person: MakePerson, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 844})
    signed_in(page, person())
    logo = page.get_by_role("link", name="Wallet, home").bounding_box()
    log_out = page.get_by_role("button", name="Log out").bounding_box()
    assert logo is not None
    assert log_out is not None
    assert log_out["x"] > logo["x"] + logo["width"]
    assert log_out["y"] < logo["y"] + logo["height"]
