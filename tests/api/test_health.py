import pytest
from httpx import ASGITransport, AsyncClient

from wallet.core.config import Settings
from wallet.main import create_app

pytestmark = pytest.mark.api


async def test_health_pings_the_database(client: AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


async def test_health_reports_an_unreachable_database(settings: Settings) -> None:
    broken = settings.model_copy(
        update={"database_url": "postgresql+asyncpg://x:y@127.0.0.1:1/none"}
    )
    async with AsyncClient(
        transport=ASGITransport(app=create_app(broken)), base_url="http://test"
    ) as c:
        r = await c.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "database": "unreachable"}
