"""FastAPI application factory."""

from collections.abc import Callable
from importlib.metadata import version
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from antifraud import rules
from antifraud.schemas import AssessmentIn, AssessmentOut, Problem

PROBLEM_MEDIA_TYPE = "application/problem+json"
_REF = "#/components/schemas/{model}"

# FastAPI's ``model=`` would document application/json.
_INVALID: dict[int | str, dict[str, Any]] = {
    422: {
        "description": "`validation_error`: the request is invalid.",
        "content": {PROBLEM_MEDIA_TYPE: {"schema": {"$ref": _REF.format(model="Problem")}}},
    }
}


def _install_openapi(app: FastAPI) -> None:
    """Add the schema that ``_INVALID`` points to: FastAPI only adds those of a ``model=``."""
    generate: Callable[[], dict[str, Any]] = app.openapi

    def openapi() -> dict[str, Any]:
        schema = generate()  # cached by FastAPI: adding the same models again changes nothing
        problem = Problem.model_json_schema(ref_template=_REF)
        schema["components"]["schemas"] |= {**problem.pop("$defs"), "Problem": problem}
        return schema

    app.openapi = openapi  # type: ignore[method-assign]


def create_app() -> FastAPI:
    app = FastAPI(title="Antifraud API", version=version("antifraud-service"))
    _install_openapi(app)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # RFC 9457, same shape as the wallet's errors. The input itself is not echoed.
        return JSONResponse(
            {
                "type": "https://errors.antifraud.local/validation_error",
                "title": "Validation error",
                "status": 422,
                "detail": "The request is invalid.",
                "code": "validation_error",
                "errors": [{"loc": list(e["loc"]), "msg": e["msg"]} for e in exc.errors()],
            },
            status_code=422,
            media_type=PROBLEM_MEDIA_TYPE,
        )

    @app.post("/v1/assessments", responses=_INVALID)
    async def create_assessment(facts: AssessmentIn) -> AssessmentOut:
        reasons = rules.assess(
            facts.amount_cents, facts.account_age_seconds, facts.first_transfer_to_recipient
        )
        return AssessmentOut(decision="denied" if reasons else "approved", reasons=reasons)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
