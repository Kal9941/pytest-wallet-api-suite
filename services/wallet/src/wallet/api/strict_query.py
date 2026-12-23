"""Refuse query parameters that a route does not declare: ``?limt=5`` must not pass for a page
of 5. FastAPI ignores them."""

from collections.abc import Iterator

from fastapi import Request
from fastapi.dependencies.models import Dependant
from fastapi.exceptions import RequestValidationError


def _declared(dependant: Dependant) -> Iterator[str]:
    yield from (field.alias for field in dependant.query_params)
    for inner in dependant.dependencies:
        yield from _declared(inner)


def refuse_unknown_query(request: Request) -> None:
    unknown = set(request.query_params) - set(_declared(request.scope["route"].dependant))
    if unknown:
        raise RequestValidationError(
            [
                {
                    "type": "extra_forbidden",
                    "loc": ("query", name),
                    "msg": "This query parameter does not exist here.",
                }
                for name in sorted(unknown)
            ]
        )
