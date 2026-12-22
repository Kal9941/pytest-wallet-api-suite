"""The review dialog without a mouse."""

import pytest
from playwright.sync_api import Page, expect

from tests.ui.conftest import MakePerson, signed_in
from tests.ui.helpers import expect_receipt, open_review

pytestmark = pytest.mark.ui

FOCUS_INSIDE = "() => document.activeElement.closest('dialog') !== null"
FOCUS_ON_PAGE = "() => !['BODY', 'HTML'].includes(document.activeElement.tagName)"


def test_dialog_by_keyboard(page: Page, person: MakePerson) -> None:
    person("Bia Reis", alias="bia.reis")
    signed_in(page, person(balance_cents=10_000))
    open_review(page, to="bia.reis", amount="40,00")
    assert page.evaluate(FOCUS_INSIDE)
    for _ in range(6):
        page.keyboard.press("Tab")
        # The browser may stop on its own toolbar, but never on the page behind the dialog.
        assert page.evaluate(FOCUS_INSIDE) or not page.evaluate(FOCUS_ON_PAGE)
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)
    review = page.get_by_role("button", name="Review")
    expect(review).to_be_focused()

    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog")).to_be_visible()
    page.get_by_role("button", name="Send now").focus()
    page.keyboard.press("Enter")
    expect_receipt(page, "R$ 40,00")
