"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import version

from fastapi import Depends, FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from wallet.api import auth, fx, health, keys, statement, transfers, wallet
from wallet.api.errors import install_error_handlers
from wallet.api.openapi import default_responses, install_openapi
from wallet.api.strict_query import refuse_unknown_query
from wallet.clients.antifraud import Antifraud, HttpAntifraud
from wallet.core.clock import Clock, SystemClock
from wallet.core.config import Settings, get_settings
from wallet.core.headers import SecurityHeaders
from wallet.db.session import make_engine
from wallet.web.app import install_web


def create_app(
    settings: Settings | None = None,
    clock: Clock | None = None,
    antifraud: Antifraud | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    # Created here, not in the lifespan: httpx.ASGITransport does not run lifespan events.
    engine = make_engine(settings.database_url)
    http_antifraud = HttpAntifraud(settings.antifraud_url, settings.antifraud_timeout_seconds)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await http_antifraud.aclose()
        await engine.dispose()

    app = FastAPI(
        title="Wallet API",
        version=version("wallet-service"),
        lifespan=lifespan,
        responses=default_responses(),
    )
    app.state.settings = settings
    app.state.clock = clock or SystemClock()
    app.state.engine = engine
    app.state.antifraud = antifraud or http_antifraud
    app.state.sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
    app.add_middleware(SecurityHeaders)
    install_error_handlers(app)
    install_openapi(app)
    app.include_router(health.router)
    for v1 in (auth, wallet, keys, transfers, statement, fx):
        app.include_router(v1.router, dependencies=[Depends(refuse_unknown_query)])
    install_web(app)
    return app
