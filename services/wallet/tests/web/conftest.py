"""The HTML routes over HTTP: same app, clock and antifraud fake as the API tests."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from tests.api.conftest import _clean as _clean
from tests.api.conftest import antifraud as antifraud
from tests.api.conftest import clock as clock

ORIGIN = "https://test"


@pytest.fixture
async def web(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """A browser stand-in: HTTPS, because the session cookie is Secure, and its own Origin."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
    ) as c:
        yield c
