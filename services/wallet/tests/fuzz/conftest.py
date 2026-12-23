"""Schemathesis fixtures: an app of its own, driven by a synchronous in-process client.

Schemathesis runs the app on one persistent event loop, so the asyncpg pool is safe. The
clock is frozen: rate-limit windows never move in the middle of a run.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
import schemathesis
from fastapi import FastAPI
from schemathesis.checks import negative_data_rejection, positive_data_acceptance
from schemathesis.python.asgi import ASGIClient

from tests.factories import PASSWORD, bearer, idem, unique_email
from tests.fakes import FakeAntifraud, FakeClock
from wallet.core.config import Settings
from wallet.core.security import create_access_token
from wallet.main import create_app


def excluded_checks(case: Any) -> list[Any]:
    """The checks this case skips; the reasons are in docs/test-strategy.md §4."""
    excluded = [positive_data_acceptance]  # business refusals are 422 on schema-valid input
    declared = {parameter.name for parameter in case.operation.query}
    if set(case.query or {}) - declared:
        excluded.append(negative_data_rejection)  # unknown query parameters are ignored
    return excluded


@pytest.fixture(autouse=True)
def _clean(clean_db: None) -> None:
    """Truncate every table after each test in this package."""


@pytest.fixture(scope="session")
def fuzz_app(settings: Settings) -> FastAPI:
    # One payer per case, all from one address: only the signup limit is out of the way.
    roomy = settings.model_copy(update={"signup_rate_limit": 1_000_000})
    return create_app(roomy, clock=FakeClock(datetime.now(UTC)), antifraud=FakeAntifraud())


@pytest.fixture(scope="session")
def api_client(fuzz_app: FastAPI) -> Iterator[Any]:
    with ASGIClient(fuzz_app) as client:  # type: ignore[arg-type]  # its ASGI type is narrower
        yield client


@pytest.fixture
def api_schema(fuzz_app: FastAPI) -> Any:
    return schemathesis.openapi.from_asgi("/openapi.json", fuzz_app)


def _signup(client: Any, email: str) -> dict[str, Any]:
    body = {"name": "Fuzz", "email": email, "password": PASSWORD}
    r = client.post("/v1/auth/signup", json=body)
    assert r.status_code == 201, r.text
    data: dict[str, Any] = r.json()
    return data


@pytest.fixture
def receiver_email(api_client: Any) -> str:
    """One receiver per test: no case ever reads its data."""
    email: str = _signup(api_client, unique_email())["email"]
    return email


@pytest.fixture
def new_payer(api_client: Any, settings: Settings) -> Callable[[], str]:
    """Create a fresh user with money and return its access token.

    The token is minted by the app's own function instead of a login: password hashing for
    hundreds of cases was most of the run time, and login has its own fuzz case.
    """

    def create() -> str:
        user_id = UUID(_signup(api_client, unique_email())["id"])
        token = create_access_token(user_id, settings)
        r = api_client.post(
            "/v1/wallet/deposits",
            json={"amount_cents": 1_000_000},
            headers={**bearer(token), **idem()},
        )
        assert r.status_code == 201, r.text
        return token

    return create


def feed_credentials(case: Any, client: Any, email: str) -> int | None:
    """Give a positive case an account, a session or a key that exists.

    Returns the only right answer, or ``None`` when the case was left as generated."""
    success = {
        "/v1/auth/login": 200,
        "/v1/auth/refresh": 200,
        "/v1/auth/logout": 204,
        "/v1/keys/{key}": 200,
    }.get(case.operation.path)
    if success is None or str(case.meta.generation.mode) != "positive":
        return None
    credentials = {"email": email, "password": PASSWORD}
    if case.operation.path == "/v1/keys/{key}":
        case.path_parameters["key"] = email
    elif case.operation.path == "/v1/auth/login":
        case.body.update(credentials)
    else:
        session = client.post("/v1/auth/login", json=credentials)
        assert session.status_code == 200, session.text
        case.body["refresh_token"] = session.json()["refresh_token"]
    return success


def prepare_case(case: Any, receiver_email: str) -> None:
    """Make valid cases meaningful. Negative cases stay untouched: overwriting one would
    hide the very input it was generated to try."""
    if str(case.meta.generation.mode) != "positive":
        return
    if "Idempotency-Key" in (case.headers or {}):
        case.headers["Idempotency-Key"] = uuid4().hex
    if (case.method, case.operation.path) == ("POST", "/v1/transfers"):
        case.body["to_key"] = receiver_email
        case.body["amount_cents"] = case.body["amount_cents"] % 1_000 + 1
        case.body["currency"] = "BRL"  # the payer's money


def feed_quote(case: Any, client: Any, token: str) -> int | None:
    """Give a positive conversion a quote of its own payer, still valid."""
    if case.operation.path != "/v1/conversions" or str(case.meta.generation.mode) != "positive":
        return None
    body = {"from_currency": "BRL", "to_currency": "USD", "amount_cents": 1_000}
    r = client.post("/v1/quotes", json=body, headers=bearer(token))
    assert r.status_code == 201, r.text
    case.body["quote_id"] = r.json()["id"]
    return 201
