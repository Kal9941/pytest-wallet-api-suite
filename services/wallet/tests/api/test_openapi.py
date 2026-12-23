from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient

from wallet.core.config import Settings
from wallet.main import create_app

pytestmark = pytest.mark.api

PROBLEM = "application/problem+json"
PROBLEM_CONTENT = {PROBLEM: {"schema": {"$ref": "#/components/schemas/Problem"}}}

V01_ROUTES = {
    "/health",
    "/v1/auth/signup",
    "/v1/auth/login",
    "/v1/auth/refresh",
    "/v1/auth/logout",
    "/v1/me",
    "/v1/wallet",
    "/v1/wallet/deposits",
    "/v1/keys/{key}",
    "/v1/transfers",
    "/v1/wallet/statement",
}
AUTHENTICATED = {
    "/v1/me",
    "/v1/wallet",
    "/v1/wallet/deposits",
    "/v1/keys/{key}",
    "/v1/transfers",
    "/v1/transfers/{transfer_id}",
    "/v1/wallet/statement",
    "/v1/quotes",
    "/v1/conversions",
}
MONEY_ROUTES = ["/v1/wallet/deposits", "/v1/transfers", "/v1/conversions"]


@pytest.fixture
def schema(app: FastAPI) -> dict[str, Any]:
    return app.openapi()


def operations(schema: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            yield path, method, operation


async def test_openapi_lists_every_v01_route(client: AsyncClient) -> None:
    r = await client.get("/openapi.json")
    assert r.status_code == 200
    assert set(r.json()["paths"]) >= V01_ROUTES


@pytest.mark.parametrize("path", MONEY_ROUTES)
async def test_openapi_documents_idempotency_responses(client: AsyncClient, path: str) -> None:
    op = (await client.get("/openapi.json")).json()["paths"][path]["post"]
    responses = op["responses"]
    assert {"201", "409", "422"} <= set(responses)
    assert "Idempotent-Replayed" in responses["201"]["headers"]
    assert "idempotency_in_progress" in responses["409"]["description"]
    assert "idempotency_key_reused" in responses["422"]["description"]
    header = next(p for p in op["parameters"] if p["name"] == "Idempotency-Key")
    assert header["in"] == "header"
    assert header["required"] is True


def test_stored_refusals_declare_the_replay_header(schema: dict[str, Any]) -> None:
    """A deposit has no refusal of its own, so nothing but its success is stored."""
    deposit, *refusing = (schema["paths"][p]["post"]["responses"] for p in MONEY_ROUTES)
    for responses in refusing:
        declared = {
            s for s, r in responses.items() if "Idempotent-Replayed" in r.get("headers", {})
        }
        assert declared == {"201", "404", "422"}
    assert "headers" not in deposit["422"]


async def test_openapi_documents_transfer_refusals(client: AsyncClient) -> None:
    responses = (await client.get("/openapi.json")).json()["paths"]["/v1/transfers"]["post"][
        "responses"
    ]
    assert "daily_limit_exceeded" in responses["422"]["description"]
    assert "concurrent_update" in responses["409"]["description"]


def test_every_error_response_uses_the_problem_schema(schema: dict[str, Any]) -> None:
    assert {"type", "title", "status", "detail", "code"} == set(
        schema["components"]["schemas"]["Problem"]["required"]
    )
    for path, method, op in operations(schema):
        for status, response in op["responses"].items():
            if int(status) >= 400 and (path, status) != ("/health", "503"):
                assert response["content"] == PROBLEM_CONTENT, (path, method, status)


def test_every_route_declares_the_default_errors(schema: dict[str, Any]) -> None:
    for path, method, op in operations(schema):
        assert {"422", "500"} <= set(op["responses"]), (path, method)
    assert "HTTPValidationError" not in schema["components"]["schemas"]


def test_routes_with_a_body_declare_400(schema: dict[str, Any]) -> None:
    for path, method, op in operations(schema):
        assert ("400" in op["responses"]) == ("requestBody" in op), (path, method)


def test_authenticated_routes_declare_bearer_and_401(schema: dict[str, Any]) -> None:
    for path, method, op in operations(schema):
        assert bool(op.get("security")) == (path in AUTHENTICATED), (path, method)
        if path in AUTHENTICATED:
            assert "401" in op["responses"], (path, method)
        assert all(p["name"].lower() != "authorization" for p in op.get("parameters", []))


@pytest.mark.parametrize("path", MONEY_ROUTES)
def test_money_routes_declare_retry_after(schema: dict[str, Any], path: str) -> None:
    assert "Retry-After" in schema["paths"][path]["post"]["responses"]["409"]["headers"]


def test_signup_declares_the_name_limits(schema: dict[str, Any]) -> None:
    name = schema["components"]["schemas"]["SignupIn"]["properties"]["name"]
    assert (name["minLength"], name["maxLength"]) == (1, 80)


def test_health_declares_its_degraded_answer(schema: dict[str, Any]) -> None:
    responses = schema["paths"]["/health"]["get"]["responses"]
    ref = {"schema": {"$ref": "#/components/schemas/HealthOut"}}
    assert responses["200"]["content"]["application/json"] == ref
    assert responses["503"]["content"]["application/json"] == ref


def test_responses_are_not_shared_by_reference(settings: Settings) -> None:
    schema = create_app(settings).openapi()
    deposit, transfer, _ = (schema["paths"][p]["post"]["responses"] for p in MONEY_ROUTES)
    assert deposit["500"]["content"] is not transfer["500"]["content"]
    assert deposit["201"]["headers"] is not transfer["201"]["headers"]


@pytest.mark.parametrize(
    ("path", "method", "status", "expression"),
    [
        ("/v1/transfers", "post", "201", "$response.body#/id"),
        ("/v1/wallet/statement", "get", "200", "$response.body#/items/0/transfer_id"),
    ],
)
def test_answers_link_to_the_receipt(
    schema: dict[str, Any], path: str, method: str, status: str, expression: str
) -> None:
    (link,) = schema["paths"][path][method]["responses"][status]["links"].values()
    assert link["operationId"] == "get_transfer"
    assert link["parameters"] == {"transfer_id": expression}
    assert schema["paths"]["/v1/transfers/{transfer_id}"]["get"]["operationId"] == "get_transfer"


def test_a_deposit_links_to_the_statement(schema: dict[str, Any]) -> None:
    deposit = schema["paths"]["/v1/wallet/deposits"]["post"]["responses"]["201"]
    (link,) = deposit["links"].values()
    assert link["operationId"] == "get_statement"
    assert schema["paths"]["/v1/wallet/statement"]["get"]["operationId"] == "get_statement"


@pytest.mark.parametrize(
    ("path", "method"),
    [
        ("/v1/auth/signup", "post"),
        ("/v1/auth/login", "post"),
        ("/v1/keys/{key}", "get"),
        ("/v1/transfers", "post"),
        ("/v1/quotes", "post"),
    ],
)
def test_throttled_routes_declare_429(schema: dict[str, Any], path: str, method: str) -> None:
    response = schema["paths"][path][method]["responses"]["429"]
    assert "rate_limited" in response["description"]
    assert "Retry-After" in response["headers"]


def test_a_quote_links_to_its_conversion(schema: dict[str, Any]) -> None:
    (link,) = schema["paths"]["/v1/quotes"]["post"]["responses"]["201"]["links"].values()
    assert link["operationId"] == "create_conversion"
    assert link["requestBody"] == {"quote_id": "$response.body#/id"}
    assert schema["paths"]["/v1/conversions"]["post"]["operationId"] == "create_conversion"


def test_quotes_and_conversions_declare_their_refusals(schema: dict[str, Any]) -> None:
    quotes, conversions = (
        schema["paths"][p]["post"]["responses"] for p in ("/v1/quotes", "/v1/conversions")
    )
    assert all(c in quotes["422"]["description"] for c in ("same_currency", "amount_too_small"))
    assert "quote_not_found" in conversions["404"]["description"]
    for code in ("quote_used", "quote_expired", "insufficient_funds"):
        assert code in conversions["422"]["description"]


def test_transfers_declare_the_antifraud_answers(schema: dict[str, Any]) -> None:
    responses = schema["paths"]["/v1/transfers"]["post"]["responses"]
    assert "transfer_denied" in responses["422"]["description"]
    assert "antifraud_unavailable" in responses["503"]["description"]
    assert "Retry-After" in responses["503"]["headers"]
