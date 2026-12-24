"""Mounts the pages and their static files on the API's app."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from wallet.web import auth, fx, home, transfers

ROUTERS = (auth.router, home.router, transfers.router, fx.router)


def install_web(app: FastAPI) -> None:
    for router in ROUTERS:
        app.include_router(router)
    app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
