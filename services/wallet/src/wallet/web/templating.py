"""Jinja2 environment. Autoescape is on: names and descriptions are untrusted text."""

from pathlib import Path
from typing import Any

from fastapi import Request, Response
from fastapi.templating import Jinja2Templates

from wallet.web.dates import format_instant, format_when
from wallet.web.money import format_brl

_templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
_templates.env.filters.update(brl=format_brl, when=format_when, instant=format_instant)


def render(
    request: Request, name: str, context: dict[str, Any] | None = None, *, status: int = 200
) -> Response:
    return _templates.TemplateResponse(request, name, context or {}, status_code=status)
