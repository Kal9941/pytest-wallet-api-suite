"""axe-core on every screen, in every state a user can land on. No rule is turned off."""

from collections.abc import Callable

import httpx
import pytest
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import Page

from tests.fakes import FakeAntifraud
from tests.ui.conftest import MakePerson
from tests.ui.screens import SCREENS, VIEWPORTS, Stage

pytestmark = [pytest.mark.ui, pytest.mark.a11y]

WCAG_22_AA = {
    "runOnly": {
        "type": "tag",
        "values": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
    }
}


@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize("screen", SCREENS)
def test_page_has_no_violations(
    page: Page,
    person: MakePerson,
    api: httpx.Client,
    antifraud: FakeAntifraud,
    pass_time: Callable[[float], None],
    screen: str,
    viewport: str,
) -> None:
    width, height = VIEWPORTS[viewport]
    page.set_viewport_size({"width": width, "height": height})
    SCREENS[screen](Stage(page, person, api, antifraud, pass_time))
    results = Axe().run(page, options=WCAG_22_AA)
    assert results.response["passes"], "axe checked nothing"
    assert results.violations_count == 0, results.generate_report()
