"""Jinja2 environment. Autoescape is on: names and descriptions are untrusted text."""

from pathlib import Path
from typing import Any

from fastapi import Request, Response
from fastapi.templating import Jinja2Templates

from wallet.web.dates import format_instant, format_when
from wallet.web.money import format_brl


def initials(name: str) -> str:
    words = name.split()
    return "".join(word[0] for word in (*words[:1], *words[1:][-1:])).upper() or "?"


def first_name(name: str) -> str:
    """A name may hold only characters that ``split`` drops (U+001C); the page still greets."""
    return next(iter(name.split()), "Hello")


def tint(name: str) -> int:
    """One of the avatar colors, always the same for the same name."""
    return sum(map(ord, name)) % 3


_templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
_templates.env.filters.update(brl=format_brl, when=format_when, instant=format_instant)
_templates.env.filters.update(initials=initials, first_name=first_name)
_templates.env.filters.update(tint=tint)


def render(
    request: Request, name: str, context: dict[str, Any] | None = None, *, status: int = 200
) -> Response:
    return _templates.TemplateResponse(request, name, context or {}, status_code=status)
