from datetime import UTC, datetime, timedelta

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.factories import balance, bearer, deposit, idem, user
from tests.fakes import FakeClock
from wallet.api.deps import UserIdDep
from wallet.api.idempotency import run_idempotent
from wallet.core.config import Settings
from wallet.main import create_app
from wallet.schemas.wallet import DepositIn, DepositOut
from wallet.services import wallet as wallet_service
from wallet.services.idempotency import fingerprint

pytestmark = pytest.mark.api

REPLAYED = "Idempotent-Replayed"
DEPOSIT_500 = fingerprint("POST", "/v1/wallet/deposits", {"amount_cents": 500})


async def test_deposit_replay_returns_the_same_answer_and_moves_money_once(
    client: AsyncClient,
) -> None:
    u = await user(client)
    headers = {**bearer(u.token), **idem("deposit-key-1")}
    r1 = await client.post("/v1/wallet/deposits", json={"amount_cents": 500}, headers=headers)
    r2 = await client.post("/v1/wallet/deposits", json={"amount_cents": 500}, headers=headers)
    assert (r1.status_code, r2.status_code) == (201, 201)
    assert r2.json() == r1.json()
    assert REPLAYED not in r1.headers
    assert r2.headers[REPLAYED] == "true"
    assert await balance(client, u.token) == 500


async def test_deposit_same_key_other_amount_is_rejected(client: AsyncClient) -> None:
    u = await user(client)
    await deposit(client, u.token, 500, key="deposit-key-1")
    r = await client.post(
        "/v1/wallet/deposits",
        json={"amount_cents": 600},
        headers={**bearer(u.token), **idem("deposit-key-1")},
    )
    assert r.status_code == 422
    assert r.json()["code"] == "idempotency_key_reused"
    assert await balance(client, u.token) == 500


async def test_deposit_same_key_reordered_json_is_a_replay(client: AsyncClient) -> None:
    u = await user(client)
    r1 = await client.post(
        "/v1/wallet/deposits",
        content='{"amount_cents":500}',
        headers={**bearer(u.token), **idem("deposit-key-1"), "Content-Type": "application/json"},
    )
    r2 = await client.post(
        "/v1/wallet/deposits",
        content=' {  "amount_cents" : 500 } ',
        headers={**bearer(u.token), **idem("deposit-key-1"), "Content-Type": "application/json"},
    )
    assert (r1.status_code, r2.status_code) == (201, 201)
    assert r2.headers[REPLAYED] == "true"
    assert await balance(client, u.token) == 500


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Idempotency-Key": "short"},
        {"Idempotency-Key": "bad key!!"},
        {"Idempotency-Key": "x" * 65},
    ],
)
async def test_deposit_requires_a_valid_idempotency_key(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    u = await user(client)
    r = await client.post(
        "/v1/wallet/deposits", json={"amount_cents": 500}, headers={**bearer(u.token), **headers}
    )
    assert r.status_code == 422
    assert r.json()["code"] == "validation_error"
    assert await balance(client, u.token) == 0


async def test_two_users_may_use_the_same_key(client: AsyncClient) -> None:
    a, b = await user(client), await user(client)
    for u in (a, b):
        r = await client.post(
            "/v1/wallet/deposits",
            json={"amount_cents": 500},
            headers={**bearer(u.token), **idem("shared-key-1")},
        )
        assert r.status_code == 201
        assert REPLAYED not in r.headers
        assert await balance(client, u.token) == 500


async def _processing_row(
    owner_engine: AsyncEngine, user_id: str, key: str, locked_until: object
) -> None:
    async with owner_engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO idempotency_keys"
                " (user_id, key, fingerprint, status, lease_id, locked_until, expires_at)"
                " VALUES (:u, :k, :fp, 'processing', gen_random_uuid(), CAST(:lu AS timestamptz),"
                " CAST(:lu AS timestamptz) + interval '1 day')"
            ),
            {"u": user_id, "k": key, "fp": DEPOSIT_500, "lu": locked_until},
        )


async def test_key_in_progress_answers_409(
    client: AsyncClient, owner_engine: AsyncEngine, clock: FakeClock
) -> None:
    u = await user(client)
    await _processing_row(owner_engine, u.id, "busy-key-1", clock.now() + timedelta(seconds=30))
    r = await client.post(
        "/v1/wallet/deposits",
        json={"amount_cents": 500},
        headers={**bearer(u.token), **idem("busy-key-1")},
    )
    assert r.status_code == 409
    assert r.json()["code"] == "idempotency_in_progress"
    assert r.headers["Retry-After"] == "1"
    assert await balance(client, u.token) == 0


async def test_stale_processing_lease_is_taken_over(
    client: AsyncClient, owner_engine: AsyncEngine, clock: FakeClock
) -> None:
    u = await user(client)
    await _processing_row(owner_engine, u.id, "stale-key-1", clock.now() + timedelta(seconds=30))
    clock.advance(seconds=31)
    r = await client.post(
        "/v1/wallet/deposits",
        json={"amount_cents": 500},
        headers={**bearer(u.token), **idem("stale-key-1")},
    )
    assert r.status_code == 201
    assert REPLAYED not in r.headers
    assert await balance(client, u.token) == 500


async def test_key_is_reusable_at_exactly_its_expiry(client: AsyncClient, clock: FakeClock) -> None:
    u = await user(client)
    await deposit(client, u.token, 500, key="daily-key-1")
    clock.advance(hours=24)
    r = await client.post(
        "/v1/wallet/deposits",
        json={"amount_cents": 700},
        headers={**bearer(u.token), **idem("daily-key-1")},
    )
    assert r.status_code == 201
    assert REPLAYED not in r.headers
    assert await balance(client, u.token) == 1_200


async def test_a_crashed_request_can_be_retried_with_the_same_key(settings: Settings) -> None:
    app = create_app(settings, clock=FakeClock(datetime(2026, 12, 21, 15, 0, tzinfo=UTC)))
    calls = {"n": 0}

    @app.post("/boom-once", status_code=201)
    async def boom_once(request: Request, body: DepositIn, user_id: UserIdDep) -> JSONResponse:
        async def operation(session: AsyncSession, _: datetime) -> DepositIn:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("crash mid-request")
            return body

        return await run_idempotent(
            request,
            user_id=user_id,
            key="crash-key-1",
            payload=body,
            status_code=201,
            operation=operation,
        )

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        u = await user(c)
        first = await c.post("/boom-once", json={"amount_cents": 500}, headers=bearer(u.token))
        second = await c.post("/boom-once", json={"amount_cents": 500}, headers=bearer(u.token))
    await app.state.engine.dispose()
    assert first.status_code == 500
    assert first.json()["code"] == "internal_error"
    assert second.status_code == 201
    assert REPLAYED not in second.headers


async def test_a_request_that_outlives_its_lease_cannot_move_money_twice(
    settings: Settings,
) -> None:
    clock = FakeClock(datetime(2026, 12, 21, 15, 0, tzinfo=UTC))
    app = create_app(settings, clock=clock)
    calls = {"n": 0}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:

        @app.post("/slow-deposit", status_code=201)
        async def slow_deposit(
            request: Request, body: DepositIn, user_id: UserIdDep
        ) -> JSONResponse:
            async def operation(session: AsyncSession, _: datetime) -> DepositOut:
                calls["n"] += 1
                if calls["n"] == 1:
                    # A is still running when its 30 s lease expires; retry B takes over.
                    clock.advance(seconds=31)
                    retry = await c.post(
                        "/slow-deposit", json=body.model_dump(), headers=request.headers
                    )
                    results["retry"] = retry.status_code
                return await wallet_service.deposit(session, user_id, body.amount_cents)

            return await run_idempotent(
                request,
                user_id=user_id,
                key="lease-key-1",
                payload=body,
                status_code=201,
                operation=operation,
            )

        results: dict[str, int] = {}
        u = await user(c)
        first = await c.post("/slow-deposit", json={"amount_cents": 500}, headers=bearer(u.token))
        final_balance = await balance(c, u.token)
    await app.state.engine.dispose()
    assert results["retry"] == 201
    assert first.status_code == 409
    assert first.json()["code"] == "idempotency_in_progress"
    assert final_balance == 500


async def test_deleted_user_with_a_valid_token_gets_401(
    client: AsyncClient, owner_engine: AsyncEngine
) -> None:
    u = await user(client)
    async with owner_engine.begin() as c:
        await c.execute(text("DELETE FROM users WHERE id = :id"), {"id": u.id})
    r = await client.post(
        "/v1/wallet/deposits", json={"amount_cents": 500}, headers={**bearer(u.token), **idem()}
    )
    assert r.status_code == 401
    assert r.json()["code"] == "unauthorized"
    async with owner_engine.connect() as c:
        left = (await c.execute(text("SELECT count(*) FROM idempotency_keys"))).scalar_one()
    assert left == 0


async def test_deposit_replay_is_byte_identical(client: AsyncClient) -> None:
    u = await user(client)
    headers = {**bearer(u.token), **idem("bytes-key-1")}
    r1 = await client.post("/v1/wallet/deposits", json={"amount_cents": 500}, headers=headers)
    r2 = await client.post("/v1/wallet/deposits", json={"amount_cents": 500}, headers=headers)
    assert r2.headers[REPLAYED] == "true"
    assert r2.content == r1.content
