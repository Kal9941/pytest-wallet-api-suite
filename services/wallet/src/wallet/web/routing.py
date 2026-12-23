"""One route class for every page: security headers, and errors as HTML instead of JSON."""

import logging
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException

from wallet.api.errors import AppError, Unauthorized
from wallet.web.outcomes import message
from wallet.web.security import redirect_to_login
from wallet.web.templating import render

logger = logging.getLogger("wallet")

HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
        "img-src 'self'; connect-src 'self'; form-action 'self'; base-uri 'none'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    # The back button must not reopen a balance after logout.
    "Cache-Control": "no-store",
}


def error_page(
    request: Request, status: int, code: str, *, title: str = "Something went wrong"
) -> Response:
    return render(request, "error.html", {"title": title, "message": message(code)}, status=status)


class HtmlRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                response = await handler(request)
            except Unauthorized:
                response = redirect_to_login(request)
            except AppError as exc:
                response = error_page(request, exc.status, exc.code)
                response.headers.update(exc.headers)
            except RequestValidationError:
                response = error_page(request, 422, "validation_error")
            except StarletteHTTPException as exc:  # the framework's own, e.g. an unreadable form
                response = error_page(request, exc.status_code, "bad_request")
                response.headers.update(exc.headers or {})
            except Exception:
                logger.exception("unhandled error on %s %s", request.method, request.url.path)
                response = error_page(request, 500, AppError.code)
            response.headers.update(HEADERS)
            return response

        return handle
