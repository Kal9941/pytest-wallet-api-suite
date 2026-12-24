"""The OpenAPI side of the error contract: every response a route can send is declared."""

import json
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from wallet.api.errors import PROBLEM_MEDIA_TYPE

Responses = dict[int | str, dict[str, Any]]

_REF = "#/components/schemas/{model}"


class ProblemError(BaseModel):
    loc: list[str | int]
    msg: str


class Problem(BaseModel):
    """RFC 9457 problem details, with a stable ``code`` clients can switch on."""

    type: str
    title: str
    status: int
    detail: str
    code: str
    errors: list[ProblemError] | None = None


def problem_response(description: str, *, retry_after: bool = False) -> dict[str, Any]:
    response: dict[str, Any] = {
        "description": description,
        # FastAPI's ``model=`` would document application/json; the app sends problem+json.
        "content": {PROBLEM_MEDIA_TYPE: {"schema": {"$ref": _REF.format(model="Problem")}}},
    }
    if retry_after:
        response["headers"] = {
            "Retry-After": {
                "description": "Seconds to wait before trying again.",
                "schema": {"type": "integer", "minimum": 1},
            }
        }
    return response


def receipt_link(expression: str) -> dict[str, Any]:
    """An OpenAPI link: the value at ``expression`` opens ``GET /v1/transfers/{transfer_id}``."""
    return {
        "receipt": {
            "operationId": "get_transfer",
            "parameters": {"transfer_id": expression},
            "description": "Open the transfer receipt.",
        }
    }


def statement_link() -> dict[str, Any]:
    """An OpenAPI link: the entry just written is the first of the statement."""
    return {
        "statement": {
            "operationId": "get_statement",
            "description": "See the entry in the statement.",
        }
    }


def conversion_link(expression: str) -> dict[str, Any]:
    """An OpenAPI link: the quote at ``expression`` can be converted."""
    return {
        "conversion": {
            "operationId": "create_conversion",
            "requestBody": {"quote_id": expression},
            "description": "Convert at the quoted price.",
        }
    }


def default_responses() -> Responses:
    """Declared on every route; a route's own 422 replaces this one."""
    return {
        422: problem_response("`validation_error`: the request is invalid."),
        500: problem_response("`internal_error`: unexpected failure, without internal details."),
    }


def unauthorized() -> Responses:
    return {401: problem_response("`unauthorized`: missing, invalid or expired access token.")}


def rate_limited(description: str) -> Responses:
    return {429: problem_response(f"`rate_limited`: {description}", retry_after=True)}


def bad_request() -> Responses:
    return {400: problem_response("`bad_request`: the body could not be parsed.")}


def install_openapi(app: FastAPI) -> None:
    generate: Callable[[], dict[str, Any]] = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            schema = generate()
            problem = Problem.model_json_schema(ref_template=_REF)
            components = schema.setdefault("components", {}).setdefault("schemas", {})
            components.update(problem.pop("$defs"))
            components["Problem"] = problem
            # A JSON round trip: FastAPI reuses one dict for a response shared by many routes.
            app.openapi_schema = json.loads(json.dumps(schema))
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]
