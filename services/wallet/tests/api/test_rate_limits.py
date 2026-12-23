"""Login, signup and key-lookup limits: boundaries, windows (fake clock) and what costs a hit."""

import asyncio
from collections import Counter

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.factories import (
    PASSWORD,
    balance,
    bearer,
    deposit,
    signup,
    transfer,
    unique_email,
    user,
)
from tests.fakes import FakeClock

pytestmark = pytest.mark.api

EMAIL = "kal@example.com"
WRONG = "wrong horse"


async def attempt(client: AsyncClient, password: str, email: str = EMAIL) -> Response:
    return await client.post("/v1/auth/login", json={"email": email, "password": password})


async def fail(client: AsyncClient, times: int) -> None:
    for _ in range(times):
        assert (await attempt(client, WRONG)).status_code == 401


async def lookup(client: AsyncClient, token: str, key: str = EMAIL) -> Response:
    return await client.get(f"/v1/keys/{key}", headers=bearer(token))


def assert_throttled(r: Response, retry_after: str) -> None:
    assert r.status_code == 429, r.text
    assert r.json()["code"] == "rate_limited"
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.headers["Retry-After"] == retry_after


async def test_sixth_attempt_is_throttled_even_with_the_right_password(
    client: AsyncClient, clock: FakeClock
) -> None:
    await signup(client, email=EMAIL)
    await fail(client, 5)
    clock.advance(seconds=1)
    assert_throttled(await attempt(client, PASSWORD), "899")


async def test_window_reopens_after_15_minutes(client: AsyncClient, clock: FakeClock) -> None:
    await signup(client, email=EMAIL)
    await fail(client, 5)
    clock.advance(seconds=899)
    assert_throttled(await attempt(client, PASSWORD), "1")
    clock.advance(seconds=1)
    assert (await attempt(client, PASSWORD)).status_code == 200


async def test_success_clears_the_bucket(client: AsyncClient) -> None:
    await signup(client, email=EMAIL)
    await fail(client, 4)
    assert (await attempt(client, PASSWORD)).status_code == 200
    await fail(client, 5)
    assert_throttled(await attempt(client, WRONG), "900")


async def test_successful_logins_are_never_throttled(client: AsyncClient) -> None:
    await signup(client, email=EMAIL)
    statuses = [(await attempt(client, PASSWORD)).status_code for _ in range(10)]
    assert statuses == [200] * 10


async def test_email_variants_share_one_bucket(client: AsyncClient) -> None:
    await signup(client, email=EMAIL)
    variants = [EMAIL, "KAL@example.com", " kal@example.com ", EMAIL, "Kal@Example.com"]
    for email in variants:
        assert (await attempt(client, WRONG, email)).status_code == 401
    assert_throttled(await attempt(client, PASSWORD), "900")


async def test_unknown_email_is_throttled_the_same_way(client: AsyncClient) -> None:
    await signup(client, email=EMAIL)
    for expected in [401] * 5 + [429]:
        known = await attempt(client, WRONG)
        unknown = await attempt(client, WRONG, "ghost@example.com")
        assert known.status_code == unknown.status_code == expected
        assert known.content == unknown.content


@pytest.mark.concurrency
async def test_parallel_guesses_never_exceed_the_limit(client: AsyncClient) -> None:
    await signup(client, email=EMAIL)
    responses = await asyncio.gather(*(attempt(client, WRONG) for _ in range(20)))
    assert Counter(r.status_code for r in responses) == Counter({401: 5, 429: 15})


async def try_signup(client: AsyncClient, email: str = EMAIL) -> Response:
    body = {"name": "Kal", "email": email, "password": PASSWORD}
    return await client.post("/v1/auth/signup", json=body)


async def test_31st_signup_from_one_address_is_throttled(
    client: AsyncClient, clock: FakeClock
) -> None:
    await signup(client, email=EMAIL)
    assert [(await try_signup(client)).status_code for _ in range(29)] == [409] * 29
    clock.advance(seconds=1)
    taken, free = await try_signup(client), await try_signup(client, unique_email())
    assert_throttled(taken, "3599")
    assert free.content == taken.content  # nothing left to learn about an email
    clock.advance(seconds=3599)
    assert (await try_signup(client, unique_email())).status_code == 201


async def test_signups_from_another_address_are_not_throttled(
    client: AsyncClient, app: FastAPI
) -> None:
    for _ in range(31):
        last = await try_signup(client)
    assert last.status_code == 429
    elsewhere = ASGITransport(app=app, client=("203.0.113.9", 50_000))
    async with AsyncClient(transport=elsewhere, base_url="http://test") as other:
        assert (await try_signup(other, unique_email())).status_code == 201


@pytest.mark.concurrency
async def test_parallel_signups_never_exceed_the_limit(client: AsyncClient) -> None:
    responses = await asyncio.gather(*(try_signup(client) for _ in range(40)))
    assert Counter(r.status_code for r in responses) == Counter({201: 1, 409: 29, 429: 10})


async def test_31st_lookup_is_throttled(client: AsyncClient, clock: FakeClock) -> None:
    me = await user(client, email=EMAIL)
    assert [(await lookup(client, me.token)).status_code for _ in range(30)] == [200] * 30
    assert_throttled(await lookup(client, me.token), "60")
    clock.advance(seconds=60)
    assert (await lookup(client, me.token)).status_code == 200


async def test_transfers_and_lookups_share_the_bucket(client: AsyncClient) -> None:
    me = await user(client, email=EMAIL)
    for _ in range(29):
        assert (await lookup(client, me.token)).status_code == 200
    r = await transfer(client, me.token, "ghost@example.com", 100)
    assert (r.status_code, r.json()["code"]) == (404, "key_not_found")
    assert_throttled(await lookup(client, me.token), "60")
    assert_throttled(await transfer(client, me.token, "ghost@example.com", 100), "60")


async def test_throttled_transfer_is_not_stored(
    client: AsyncClient, clock: FakeClock, owner_engine: AsyncEngine
) -> None:
    a, b = await user(client, email=EMAIL), await user(client)
    await deposit(client, a.token, 1_000)
    for _ in range(30):
        await lookup(client, a.token)
    assert_throttled(await transfer(client, a.token, b.email, 300, key="throttled-key"), "60")
    async with owner_engine.connect() as c:
        rows = await c.scalar(
            text("SELECT count(*) FROM idempotency_keys WHERE key = 'throttled-key'")
        )
    assert rows == 0
    clock.advance(seconds=60)
    r = await transfer(client, a.token, b.email, 300, key="throttled-key")
    assert r.status_code == 201, r.text
    assert "Idempotent-Replayed" not in r.headers
    assert await balance(client, a.token) == 700


async def test_replays_cost_a_lookup(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    await deposit(client, a.token, 1_000)
    statuses = [
        (await transfer(client, a.token, b.email, 300, key="replayed-key")).status_code
        for _ in range(31)
    ]
    assert statuses == [201] * 30 + [429]
    assert await balance(client, a.token) == 700


async def test_one_users_lookups_do_not_throttle_another(client: AsyncClient) -> None:
    a, b = await user(client, email=EMAIL), await user(client)
    for _ in range(30):
        await lookup(client, a.token)
    assert (await lookup(client, a.token)).status_code == 429
    assert (await lookup(client, b.token)).status_code == 200
