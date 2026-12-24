"""Every screen against its committed picture, always in the same browser and system."""

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Page

from tests.fakes import FakeAntifraud
from tests.ui.conftest import MakePerson
from tests.ui.screens import SCREENS, VIEWPORTS, Stage
from tests.ui.visual import UPDATE, compare

pytestmark = [pytest.mark.ui, pytest.mark.visual]

BASELINES = Path(__file__).parent / "baselines"
PICTURES = [
    "login",
    "signup",
    "home",
    "home-dollar",
    "transfer",
    "review",
    "receipt",
    "transfer-error",
    "convert",
    "price",
    "price-expired",
]

# A mask would still follow the width of the text under it, and an id can even wrap a line.
FREEZE = """() => {
  const fixed = {
    "td.when": "Today, 12:00",
    "[data-testid=receipt-date]": "22 Dec 2026, 12:00",
    "[data-testid=receipt-id]": "00000000-0000-4000-8000-000000000000",
  };
  for (const [selector, text] of Object.entries(fixed))
    for (const element of document.querySelectorAll(selector)) element.textContent = text;
}"""


@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("screen", PICTURES)
def test_screen_matches_its_baseline(
    page: Page,
    person: MakePerson,
    api: httpx.Client,
    antifraud: FakeAntifraud,
    pass_time: Callable[[float], None],
    request: pytest.FixtureRequest,
    screen: str,
    viewport: str,
) -> None:
    if not request.config.getoption("--browser-image"):
        pytest.fail("pictures depend on the system's fonts: run with --browser-image")
    width, height = VIEWPORTS[viewport]
    page.set_viewport_size({"width": width, "height": height})
    SCREENS[screen](Stage(page, person, api, antifraud, pass_time))
    page.evaluate("() => document.fonts.ready.then(() => true)")
    page.evaluate(FREEZE)
    shot = page.screenshot(animations="disabled", full_page=True)
    name = f"{screen}-{viewport}.png"
    compare(shot, BASELINES / name, update=bool(request.config.getoption(UPDATE)))
