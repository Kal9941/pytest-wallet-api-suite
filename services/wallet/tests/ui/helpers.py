"""The steps several journeys share."""

from playwright.sync_api import Page, expect


def open_review(page: Page, *, to: str, amount: str, description: str = "") -> None:
    page.goto("/transfer")
    page.get_by_label("Amount").fill(amount)
    page.get_by_label("To (email or alias)").fill(to)
    page.get_by_label("Description (optional)").fill(description)
    page.get_by_role("button", name="Review").click()
    expect(page.get_by_role("dialog")).to_be_visible()


def open_price(page: Page, *, amount: str) -> None:
    """From reais to dollars, the choice the page starts with."""
    page.goto("/convert")
    page.get_by_label("Amount").fill(amount)
    page.get_by_role("button", name="See the price").click()
    expect(page.get_by_role("dialog")).to_be_visible()


def expect_receipt(page: Page, amount: str) -> str:
    """Wait for the receipt; return its id."""
    expect(page.get_by_test_id("receipt-amount")).to_have_text(amount)
    return page.get_by_test_id("receipt-id").inner_text()
