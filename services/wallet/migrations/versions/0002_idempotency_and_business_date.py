"""Idempotency keys and transfer business dates.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "idempotency_keys",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        # Fencing token: new on every reservation or takeover; only its holder may finish.
        sa.Column("lease_id", sa.Uuid(), nullable=False),
        sa.Column("response_status", sa.Integer()),
        sa.Column("response_body", postgresql.JSONB()),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.UniqueConstraint("user_id", "key", name="idempotency_keys_user_key"),
        sa.CheckConstraint("status IN ('processing', 'completed')", name="idempotency_keys_status"),
    )
    op.add_column("transfers", sa.Column("business_date", sa.Date()))
    op.execute(
        "UPDATE transfers SET business_date = (created_at AT TIME ZONE 'America/Sao_Paulo')::date"
    )
    op.alter_column("transfers", "business_date", nullable=False)
    op.create_index("transfers_sender_day", "transfers", ["from_wallet_id", "business_date"])
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON idempotency_keys TO wallet_app")


def downgrade() -> None:
    op.drop_index("transfers_sender_day", table_name="transfers")
    op.drop_column("transfers", "business_date")
    op.drop_table("idempotency_keys")
