"""FastAPI application factory."""

from importlib.metadata import version

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from antifraud import rules
from antifraud.schemas import AssessmentIn, AssessmentOut


def create_app() -> FastAPI:
    app = FastAPI(title="Antifraud API", version=version("antifraud-service"))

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
            media_type="application/problem+json",
        )

    @app.post("/v1/assessments")
    async def create_assessment(facts: AssessmentIn) -> AssessmentOut:
        reasons = rules.assess(
            facts.amount_cents, facts.account_age_seconds, facts.first_transfer_to_recipient
        )
        return AssessmentOut(decision="denied" if reasons else "approved", reasons=reasons)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
