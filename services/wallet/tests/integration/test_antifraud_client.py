"""The antifraud client against a real local HTTP server that misbehaves on purpose."""

import asyncio
import json
import socket
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import pytest
import uvicorn

from wallet.api.errors import AntifraudUnavailable
from wallet.clients import antifraud
from wallet.clients.antifraud import Assessment, HttpAntifraud, TransferFacts

pytestmark = pytest.mark.integration

FACTS = TransferFacts(amount_cents=500, account_age_seconds=90, first_transfer_to_recipient=True)
# Parameters are text on purpose: Allure shows every bytes value as "<class 'bytes'>" and then
# folds the cases into one.
APPROVED = b'{"decision": "approved", "reasons": []}'
DEADLINE = 0.3


@dataclass
class Server:
    """Answers every request with ``status`` and ``body``, or through ``respond``."""

    url: str = ""
    status: int = 200
    body: bytes = APPROVED
    headers: dict[str, str] = field(default_factory=dict)
    respond: Callable[[asyncio.StreamWriter], Awaitable[None]] | None = None
    requests: list[tuple[str, bytes]] = field(default_factory=list)

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            length = next(
                int(line.split(":")[1])
                for line in head.split("\r\n")
                if line.lower().startswith("content-length:")
            )
            self.requests.append((head.split("\r\n")[0], await reader.readexactly(length)))
            if self.respond is not None:
                await self.respond(writer)
                return
            extra = "".join(f"{k}: {v}\r\n" for k, v in self.headers.items())
            writer.write(
                f"HTTP/1.1 {self.status} X\r\nContent-Length: {len(self.body)}\r\n"
                f"Connection: close\r\n{extra}\r\n".encode()
                + self.body
            )
            await writer.drain()
        except ConnectionError:
            pass  # the client gave up: that is what some tests are about
        finally:
            writer.close()


Serve = Callable[..., Awaitable[Server]]


@pytest.fixture
async def serve() -> AsyncIterator[Serve]:
    running: list[asyncio.Server] = []

    async def start(**options: Any) -> Server:
        server = Server(**options)
        listener = await asyncio.start_server(server.handle, "127.0.0.1", 0)
        running.append(listener)
        server.url = f"http://127.0.0.1:{listener.sockets[0].getsockname()[1]}"
        return server

    yield start
    for listener in running:
        listener.close()


async def ask(url: str) -> Assessment:
    client = HttpAntifraud(url, DEADLINE)
    try:
        return await client.assess(FACTS)
    finally:
        await client.aclose()


def closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port: int = s.getsockname()[1]
        return port


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (APPROVED.decode(), Assessment(True, ())),
        (
            '{"decision": "denied", "reasons": ["new_account_high_amount"]}',
            Assessment(False, ("new_account_high_amount",)),
        ),
        ('{"decision": "denied", "reasons": ["a_new_rule"]}', Assessment(False, ("a_new_rule",))),
        ('{"decision": "approved", "reasons": [], "score": 7}', Assessment(True, ())),
    ],
    ids=["approved", "denied", "unknown-reason", "extra-field"],
)
async def test_reads_a_decision(serve: Serve, body: str, expected: Assessment) -> None:
    server = await serve(body=body.encode())
    assert await ask(server.url) == expected


async def test_sends_only_the_facts(serve: Serve) -> None:
    server = await serve()
    await ask(server.url)
    ((line, body),) = server.requests
    assert line == "POST /v1/assessments HTTP/1.1"
    assert json.loads(body) == {
        "amount_cents": 500,
        "account_age_seconds": 90,
        "first_transfer_to_recipient": True,
    }


@pytest.mark.parametrize("status", [500, 422, 201])
async def test_any_status_but_200_is_unavailable(serve: Serve, status: int) -> None:
    """The body says "approved": the status alone must refuse it."""
    server = await serve(status=status)
    with pytest.raises(AntifraudUnavailable):
        await ask(server.url)


async def test_redirect_is_not_followed(serve: Serve) -> None:
    elsewhere = await serve()
    server = await serve(status=307, headers={"Location": f"{elsewhere.url}/v1/assessments"})
    with pytest.raises(AntifraudUnavailable):
        await ask(server.url)
    assert elsewhere.requests == []


@pytest.mark.parametrize(
    "body",
    [
        "",
        "<html>ok</html>",
        "\xff\xfe",
        '["approved"]',
        '{"decision": "APPROVED", "reasons": []}',
        '{"decision": "maybe", "reasons": []}',
        '{"reasons": []}',
        '{"decision": "approved"}',
        '{"decision": "approved", "reasons": "none"}',
        '{"decision": "approved", "reasons": ["new_account_high_amount"]}',
    ],
)
async def test_answer_outside_the_contract_is_unavailable(serve: Serve, body: str) -> None:
    # latin-1 keeps \xff\xfe as two bytes that are not valid UTF-8; the rest is ASCII.
    server = await serve(body=body.encode("latin-1"))
    with pytest.raises(AntifraudUnavailable):
        await ask(server.url)


async def test_connection_refused_is_unavailable() -> None:
    with pytest.raises(AntifraudUnavailable):
        await ask(f"http://127.0.0.1:{closed_port()}")


async def _never(_: asyncio.StreamWriter) -> None:
    await asyncio.sleep(5)


async def _drip(writer: asyncio.StreamWriter) -> None:
    """A byte every 50 ms: each read succeeds, so only a total deadline stops it."""
    writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
    for _ in range(100):
        writer.write(b" ")
        await writer.drain()
        await asyncio.sleep(0.05)


SLOW = {"silent": _never, "dripping": _drip}


@pytest.mark.parametrize("behavior", ["silent", "dripping"])
async def test_slow_answer_is_unavailable(serve: Serve, behavior: str) -> None:
    server = await serve(respond=SLOW[behavior])
    started = time.monotonic()
    with pytest.raises(AntifraudUnavailable):
        await ask(server.url)
    assert DEADLINE * 0.9 <= time.monotonic() - started < 1
    assert len(server.requests) == 1  # no automatic retry


async def test_ignores_proxy_settings(serve: Serve, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HTTP_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(name, f"http://127.0.0.1:{closed_port()}")
    monkeypatch.delenv("NO_PROXY", raising=False)
    server = await serve()
    assert (await ask(server.url)).approved


async def test_trailing_slash_in_the_url(serve: Serve) -> None:
    server = await serve()
    await ask(f"{server.url}/")
    assert server.requests[0][0] == "POST /v1/assessments HTTP/1.1"


def test_unavailable_is_a_retryable_answer_that_is_never_stored() -> None:
    error = AntifraudUnavailable()
    assert (error.status, error.code) == (503, "antifraud_unavailable")
    assert error.headers == {"Retry-After": "5"}
    assert error.stored is False


async def test_an_idle_connection_is_dropped_before_the_server_closes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Both sides used to give up at 5 s: a transfer at that instant met a closing connection."""
    server_closes_after = uvicorn.Config("unused:app").timeout_keep_alive
    assert server_closes_after > antifraud.KEEPALIVE_SECONDS

    connections = 0

    async def keep_open(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal connections
        connections += 1
        while head := await reader.readuntil(b"\r\n\r\n"):
            length = int(head.lower().split(b"content-length:")[1].split(b"\r\n")[0])
            await reader.readexactly(length)
            writer.write(b"HTTP/1.1 200 X\r\nContent-Length: %d\r\n\r\n" % len(APPROVED))
            writer.write(APPROVED)

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await keep_open(reader, writer)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass  # the client hung up
        finally:
            writer.close()

    monkeypatch.setattr(antifraud, "KEEPALIVE_SECONDS", 0.2)
    listener = await asyncio.start_server(handle, "127.0.0.1", 0)
    client = HttpAntifraud(f"http://127.0.0.1:{listener.sockets[0].getsockname()[1]}", 2)
    try:
        await client.assess(FACTS)
        await client.assess(FACTS)
        assert connections == 1  # busy: the connection is reused
        await asyncio.sleep(0.4)
        await client.assess(FACTS)
        assert connections == 2  # idle for too long: a new one
    finally:
        await client.aclose()
        listener.close()
