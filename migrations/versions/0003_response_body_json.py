"""Store idempotent answers as JSON text so replays are byte-identical.

JSONB reorders object keys; JSON keeps the text exactly as written.

Rows stored before this migration keep JSONB key order, so their replays are the same JSON
but not the same bytes until they expire (24 h).

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE idempotency_keys ALTER COLUMN response_body TYPE json"
        " USING response_body::json"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE idempotency_keys ALTER COLUMN response_body TYPE jsonb"
        " USING response_body::jsonb"
    )
