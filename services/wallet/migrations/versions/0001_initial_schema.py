"""Initial schema: users, keys, wallets, transfers, ledger, refresh tokens.

Revision ID: 0001
Revises:
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)
NOW = sa.text("clock_timestamp()")


def _id() -> sa.Column[uuid.UUID]:
    return sa.Column(
        "id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")
    )


def upgrade() -> None:
    op.create_table(
        "users",
        _id(),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=NOW),
    )
    op.create_table(
        "keys",
        _id(),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", sa.String(5), nullable=False),
        sa.Column("value", sa.String(320), nullable=False, unique=True),
        sa.CheckConstraint("type IN ('email', 'alias')", name="keys_type"),
    )
    op.create_table(
        "wallets",
        _id(),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("balance_cents", sa.BigInteger(), nullable=False, server_default=sa.text("0")),
        sa.CheckConstraint("balance_cents >= 0", name="wallets_balance_non_negative"),
    )
    op.create_table(
        "transfers",
        _id(),
        sa.Column(
            "from_wallet_id", UUID(as_uuid=True), sa.ForeignKey("wallets.id"), nullable=False
        ),
        sa.Column("to_wallet_id", UUID(as_uuid=True), sa.ForeignKey("wallets.id"), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.String(140)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=NOW),
        sa.CheckConstraint("amount_cents > 0", name="transfers_amount_positive"),
    )
    op.create_table(
        "ledger_entries",
        _id(),
        sa.Column("wallet_id", UUID(as_uuid=True), sa.ForeignKey("wallets.id"), nullable=False),
        sa.Column("type", sa.String(12), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("transfer_id", UUID(as_uuid=True), sa.ForeignKey("transfers.id")),
        sa.Column("description", sa.String(140)),
        sa.Column("created_at", TS, nullable=False, server_default=NOW),
        sa.CheckConstraint(
            "type IN ('deposit', 'transfer_in', 'transfer_out')", name="ledger_entries_type"
        ),
    )
    op.create_index(
        "ledger_entries_statement",
        "ledger_entries",
        ["wallet_id", sa.text("created_at DESC"), sa.text("id DESC")],
    )
    op.create_table(
        "refresh_tokens",
        _id(),
        sa.Column(
            "user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("family_id", UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("parent_id", UUID(as_uuid=True), sa.ForeignKey("refresh_tokens.id")),
        sa.Column("revoked_at", TS),
        sa.Column("expires_at", TS, nullable=False),
        sa.Column("created_at", TS, nullable=False, server_default=NOW),
    )
    op.create_index("refresh_tokens_family", "refresh_tokens", ["family_id"])

    # The app role (scripts/db/create_app_role.sql) may never rewrite the ledger.
    op.execute("GRANT USAGE ON SCHEMA public TO wallet_app")
    op.execute("GRANT SELECT, INSERT ON ledger_entries TO wallet_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE ON users, keys, wallets, transfers, refresh_tokens"
        " TO wallet_app"
    )


def downgrade() -> None:
    for table in ("refresh_tokens", "ledger_entries", "transfers", "wallets", "keys", "users"):
        op.drop_table(table)
