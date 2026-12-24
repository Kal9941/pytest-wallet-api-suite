"""Migrations up and down on a dedicated container (never the shared suite database)."""

import pytest
from alembic import command
from testcontainers.community.postgres import PostgresContainer

from tests.conftest import DB, OWNER, new_container, prepare

pytestmark = pytest.mark.integration


def _sql(container: PostgresContainer, statement: str) -> str:
    code, out = container.exec(
        ["psql", "-v", "ON_ERROR_STOP=1", "-U", OWNER, "-d", DB, "-tAc", statement]
    )
    assert code == 0, out
    return str(out.decode()).strip()


def test_migrations_backfill_and_downgrade() -> None:
    with new_container() as pg:
        cfg = prepare(pg)
        command.upgrade(cfg, "0001")
        _sql(
            pg,
            "WITH u AS (INSERT INTO users (name, email, password_hash)"
            " VALUES ('A', 'a@example.com', 'x'), ('B', 'b@example.com', 'x') RETURNING id),"
            " w AS (INSERT INTO wallets (user_id) SELECT id FROM u RETURNING id)"
            " INSERT INTO transfers"
            " (from_wallet_id, to_wallet_id, amount_cents, status, created_at)"
            " SELECT min(id::text)::uuid, max(id::text)::uuid, 100, 'completed',"
            " '2026-12-22 02:30:00+00' FROM w",
        )

        command.upgrade(cfg, "0002")
        # 02:30 UTC is 23:30 of the previous day in São Paulo.
        assert _sql(pg, "SELECT business_date FROM transfers") == "2026-12-21"

        command.upgrade(cfg, "head")
        _sql(
            pg,
            "INSERT INTO idempotency_keys (user_id, key, fingerprint, status, lease_id,"
            " response_status, response_body, locked_until, expires_at)"
            " SELECT id, 'key-00000001', 'f', 'completed', gen_random_uuid(), 201,"
            ' \'{"b":1,"a":2}\', now(), now() FROM users LIMIT 1',
        )
        assert _sql(pg, "SELECT response_body::text FROM idempotency_keys") == '{"b":1,"a":2}'

        _sql(pg, "INSERT INTO rate_limits (bucket, window_start, count) VALUES ('b', now(), 1)")
        command.downgrade(cfg, "0003")
        assert _sql(pg, "SELECT to_regclass('rate_limits') IS NULL") == "t"

        command.downgrade(cfg, "0002")
        assert _sql(pg, "SELECT pg_typeof(response_body) FROM idempotency_keys") == "jsonb"
        assert _sql(pg, "SELECT response_body->>'a' FROM idempotency_keys") == "2"

        command.downgrade(cfg, "0001")
        assert _sql(pg, "SELECT to_regclass('idempotency_keys') IS NULL") == "t"
        assert (
            _sql(
                pg,
                "SELECT count(*) FROM information_schema.columns"
                " WHERE table_name = 'transfers' AND column_name = 'business_date'",
            )
            == "0"
        )

        command.upgrade(cfg, "head")
        assert _sql(pg, "SELECT version_num FROM alembic_version") == "0005"
