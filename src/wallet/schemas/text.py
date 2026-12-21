"""Text rules shared by request models."""

from typing import Annotated

from pydantic import AfterValidator


def reject_nul(value: str) -> str:
    """PostgreSQL text cannot store U+0000: refuse it at the boundary (422), not in the DB (500)."""
    if "\x00" in value:
        raise ValueError("must not contain NUL characters")
    return value


NoNul = AfterValidator(reject_nul)
SafeStr = Annotated[str, NoNul]
