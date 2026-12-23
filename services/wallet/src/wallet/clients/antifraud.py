"""Client of the antifraud service. It fails closed: anything but a valid decision, received
inside the deadline, is ``AntifraudUnavailable``. There is no automatic retry."""

import asyncio
import logging
from dataclasses import asdict, dataclass
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict

from wallet.api.errors import AntifraudUnavailable

logger = logging.getLogger("wallet")

# uvicorn closes an idle connection after 5 s. Letting go first means that a transfer never
# leaves on a connection the server is closing.
KEEPALIVE_SECONDS = 2.0


@dataclass(frozen=True)
class TransferFacts:
    """All the antifraud service learns about a transfer: nothing that identifies a person."""

    amount_cents: int
    account_age_seconds: int
    first_transfer_to_recipient: bool


@dataclass(frozen=True)
class Assessment:
    approved: bool
    reasons: tuple[str, ...]


class Antifraud(Protocol):
    async def assess(self, facts: TransferFacts) -> Assessment:
        """Raises ``AntifraudUnavailable`` when there is no usable decision."""
        ...


class _Answer(BaseModel):
    # Unknown fields are ignored: the provider may add some without breaking the wallet.
    model_config = ConfigDict(strict=True)

    decision: Literal["approved", "denied"]
    reasons: list[str]


def parse_assessment(body: bytes) -> Assessment:
    """Raises ``ValueError`` when the body is outside the contract."""
    answer = _Answer.model_validate_json(body)
    approved = answer.decision == "approved"
    if approved and answer.reasons:
        raise ValueError("approved with reasons")
    return Assessment(approved, tuple(answer.reasons))


class HttpAntifraud:
    def __init__(self, base_url: str, timeout_seconds: float) -> None:
        self._timeout_seconds = timeout_seconds
        # trust_env=False: an internal call never goes through a proxy from the environment.
        # httpx applies its timeout to each read, which a dripping server never exceeds: the
        # deadline in ``assess`` is the one that covers the whole call.
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout_seconds,
            trust_env=False,
            follow_redirects=False,
            limits=httpx.Limits(
                max_connections=100,  # with the next one, httpx's defaults
                max_keepalive_connections=20,
                keepalive_expiry=KEEPALIVE_SECONDS,
            ),
        )

    async def assess(self, facts: TransferFacts) -> Assessment:
        try:
            async with asyncio.timeout(self._timeout_seconds):
                response = await self._client.post("/v1/assessments", json=asdict(facts))
            if response.status_code != 200:
                raise ValueError(f"unexpected status {response.status_code}")
            return parse_assessment(response.content)
        except (httpx.HTTPError, TimeoutError, ValueError) as exc:
            logger.warning("antifraud unavailable: %s: %s", type(exc).__name__, exc)
            raise AntifraudUnavailable from exc

    async def aclose(self) -> None:
        await self._client.aclose()
