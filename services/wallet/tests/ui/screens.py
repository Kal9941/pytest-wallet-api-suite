"""How to reach each screen and state. Accessibility and visual tests open the same ones."""

from collections.abc import Callable
from dataclasses import dataclass, field

import httpx
from playwright.sync_api import Page, expect

from tests.fakes import FakeAntifraud
from tests.ui.conftest import MakePerson, Person, deposit, signed_in
from tests.ui.helpers import expect_receipt, open_price, open_review
from wallet.api.errors import AntifraudUnavailable

VIEWPORTS = {"desktop": (1280, 800), "phone": (390, 844)}


@dataclass
class Stage:
    page: Page
    person: MakePerson
    api: httpx.Client
    antifraud: FakeAntifraud
    pass_time: Callable[[float], None]
    ana: Person = field(init=False)

    def enter(self, *, money: bool = True) -> None:
        """Ana, always the same: fixed names, keys and amounts make comparable pictures."""
        self.person("Bruno Lima", alias="bruno.lima", email="bruno@example.com")
        ana = self.person("Ana Souza", alias="ana.souza", email="ana@example.com")
        if money:
            deposit(self.api, ana, 25_000)
            deposit(self.api, ana, 100_000)
            sent = {"to_key": "bruno.lima", "amount_cents": 4_590, "description": "Taxi"}
            headers = ana.headers | {"Idempotency-Key": "screens-transfer"}
            self.api.post("/v1/transfers", json=sent, headers=headers).raise_for_status()
        signed_in(self.page, ana)
        self.ana = ana  # for screens that need more requests

    def review(self, amount: str = "200,00") -> None:
        self.enter()
        open_review(self.page, to="bruno.lima", amount=amount, description="Trip share")


def login(s: Stage) -> None:
    s.page.goto("/login")


def login_error(s: Stage) -> None:
    s.page.goto("/login")
    s.page.get_by_label("Email").fill("ana@example.com")
    s.page.get_by_label("Password").fill("wrong password")
    s.page.get_by_role("button", name="Log in").click()
    expect(s.page.get_by_role("alert")).to_be_visible()


def signup(s: Stage) -> None:
    s.page.goto("/signup")


def signup_errors(s: Stage) -> None:
    s.page.goto("/signup")
    s.page.get_by_label("Alias (optional)").fill("a!")
    s.page.get_by_role("button", name="Create account").click()
    expect(s.page.get_by_text("Use 8 to 128 characters.")).to_be_visible()


def home_empty(s: Stage) -> None:
    s.enter(money=False)


def home(s: Stage) -> None:
    s.enter()


def transfer(s: Stage) -> None:
    s.enter()
    s.page.goto("/transfer")


def transfer_error(s: Stage) -> None:
    s.review(amount="1.500,00")
    s.page.get_by_role("button", name="Send now").click()
    expect(s.page.get_by_text("Your balance does not cover this transfer.")).to_be_visible()
    # The focus, and its outline, arrive a moment after the text.
    expect(s.page.get_by_label("Amount")).to_be_focused()


def review(s: Stage) -> None:
    s.review()


def pending(s: Stage) -> None:
    s.review()
    s.antifraud.answer = AntifraudUnavailable()
    s.page.get_by_role("button", name="Send now").click()
    expect(s.page.get_by_role("button", name="Try again")).to_be_visible()


def receipt(s: Stage) -> None:
    s.review()
    s.page.get_by_role("button", name="Send now").click()
    expect_receipt(s.page, "R$ 200,00")


def home_dollar(s: Stage) -> None:
    """A deposit, a conversion and a payment, all in dollars."""
    price(s)
    s.page.get_by_role("button", name="Convert now").click()
    expect(s.page.get_by_test_id("balance")).to_have_text("US$ 18,40")
    body = {"to_key": "bruno.lima", "amount_cents": 1_200, "currency": "USD"}
    headers = s.ana.headers | {"Idempotency-Key": "screens-dollar"}
    s.api.post("/v1/transfers", json=body, headers=headers).raise_for_status()
    deposit(s.api, s.ana, 5_000, "USD")
    s.page.goto("/?currency=USD")
    expect(s.page.get_by_test_id("balance")).to_have_text("US$ 56,40")


def convert(s: Stage) -> None:
    s.enter()
    s.page.goto("/convert")


def convert_error(s: Stage) -> None:
    convert(s)
    s.page.get_by_label("To", exact=True).select_option("BRL")
    s.page.get_by_label("Amount").fill("100,00")
    s.page.get_by_role("button", name="See the price").click()
    expect(s.page.get_by_text("Choose another currency.")).to_be_visible()
    expect(s.page.get_by_label("To", exact=True)).to_be_focused()


def price(s: Stage) -> None:
    s.enter()
    open_price(s.page, amount="100,00")


def price_expired(s: Stage) -> None:
    price(s)
    s.pass_time(61)
    s.page.get_by_role("button", name="Convert now").click()
    expect(s.page.get_by_role("alert")).to_be_focused()


def error_page(s: Stage) -> None:
    s.enter()
    s.page.goto("/receipts/none")
    expect(s.page.get_by_role("heading", name="Receipt not found")).to_be_visible()


Open = Callable[[Stage], None]
SCREENS: dict[str, Open] = {
    "login": login,
    "login-error": login_error,
    "signup": signup,
    "signup-errors": signup_errors,
    "home-empty": home_empty,
    "home": home,
    "transfer": transfer,
    "transfer-error": transfer_error,
    "review": review,
    "pending": pending,
    "receipt": receipt,
    "home-dollar": home_dollar,
    "convert": convert,
    "convert-error": convert_error,
    "price": price,
    "price-expired": price_expired,
    "error-page": error_page,
}
