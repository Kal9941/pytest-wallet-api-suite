"""The base of every request body."""

from pydantic import BaseModel, ConfigDict


class Body(BaseModel):
    """Refuses unknown fields: a misspelled ``curency`` must not move money in reais."""

    model_config = ConfigDict(extra="forbid")
