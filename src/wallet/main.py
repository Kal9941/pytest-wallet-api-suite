"""FastAPI application factory."""

from importlib.metadata import version

from fastapi import FastAPI

from wallet.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Wallet API", version=version("pytest-wallet-api-suite"))
    app.state.settings = settings
    return app
