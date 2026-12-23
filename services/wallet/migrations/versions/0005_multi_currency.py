"""One wallet per currency, the wallets of the house, rates, quotes and conversions.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CURRENCIES = "('BRL', 'USD', 'EUR')"
OLD_TYPES = "type IN ('deposit', 'transfer_in', 'transfer_out')"
NEW_TYPES = "type IN ('deposit', 'transfer_in', 'transfer_out', 'convert_in', 'convert_out')"
TS = sa.DateTime(timezone=True)


def _id() -> sa.Column[UUID]:
    return sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()"))


def _created_at() -> sa.Column[datetime]:
    return sa.Column("created_at", TS, nullable=False, server_default=sa.text("clock_timestamp()"))


def _currency(name: str) -> sa.Column[str]:
    return sa.Column(name, sa.String(3), nullable=False)


def _cents(name: str) -> sa.Column[int]:
    return sa.Column(name, sa.BigInteger(), nullable=False)


def upgrade() -> None:
    # Everything that exists is in reais.
    for table in ("wallets", "transfers"):
        op.add_column(
            table, sa.Column("currency", sa.String(3), nullable=False, server_default="BRL")
        )
        op.create_check_constraint(f"{table}_currency", table, f"currency IN {CURRENCIES}")

    op.drop_constraint("wallets_user_id_key", "wallets", type_="unique")
    op.create_unique_constraint("wallets_user_currency", "wallets", ["user_id", "currency"])
    op.alter_column("wallets", "user_id", nullable=True)
    op.alter_column("wallets", "balance_cents", nullable=True)
    op.create_check_constraint(
        "wallets_person_or_house", "wallets", "(user_id IS NULL) = (balance_cents IS NULL)"
    )
    op.create_index(
        "wallets_house_currency",
        "wallets",
        ["currency"],
        unique=True,
        postgresql_where=sa.text("user_id IS NULL"),
    )
    op.execute(
        "INSERT INTO wallets (user_id, currency)"
        " SELECT u.id, c.currency FROM users u CROSS JOIN (VALUES ('USD'), ('EUR')) c (currency)"
    )
    # The house keeps no balance: it is the sum of its entries, so no conversion waits for it.
    op.execute(
        "INSERT INTO wallets (user_id, currency, balance_cents)"
        " VALUES (NULL, 'BRL', NULL), (NULL, 'USD', NULL), (NULL, 'EUR', NULL)"
    )

    op.add_column("transfers", sa.Column("brl_cents", sa.BigInteger()))
    op.execute("UPDATE transfers SET brl_cents = amount_cents")
    op.alter_column("transfers", "brl_cents", nullable=False)
    op.create_check_constraint("transfers_brl_positive", "transfers", "brl_cents > 0")

    op.create_table(
        "fx_rates",
        _id(),
        _currency("currency"),
        _cents("brl_micros"),
        sa.Column("valid_from", TS, nullable=False),
        sa.UniqueConstraint("currency", "valid_from", name="fx_rates_currency_from"),
        sa.CheckConstraint(f"currency IN {CURRENCIES}", name="fx_rates_currency"),
        sa.CheckConstraint("brl_micros > 0", name="fx_rates_positive"),
        sa.CheckConstraint("currency <> 'BRL' OR brl_micros = 1000000", name="fx_rates_real"),
    )
    # Demonstration rates.
    op.execute(
        "INSERT INTO fx_rates (currency, brl_micros, valid_from) VALUES"
        " ('BRL', 1000000, '2026-01-01 00:00+00'),"
        " ('USD', 5432100, '2026-01-01 00:00+00'),"
        " ('EUR', 6321000, '2026-01-01 00:00+00')"
    )
    op.create_table(
        "quotes",
        _id(),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        _currency("from_currency"),
        _currency("to_currency"),
        _cents("from_cents"),
        _cents("to_cents"),
        _cents("rate_from"),
        _cents("rate_to"),
        _cents("remainder"),
        _created_at(),
        sa.Column("expires_at", TS, nullable=False),
        sa.CheckConstraint(
            f"from_currency IN {CURRENCIES} AND to_currency IN {CURRENCIES}",
            name="quotes_currencies",
        ),
        sa.CheckConstraint("from_currency <> to_currency", name="quotes_two_currencies"),
        sa.CheckConstraint("from_cents > 0 AND to_cents > 0", name="quotes_positive"),
        sa.CheckConstraint(
            "from_cents::numeric * rate_from = to_cents::numeric * rate_to + remainder"
            " AND remainder >= 0 AND remainder < rate_to",
            name="quotes_adds_up",
        ),
    )
    op.create_table(
        "conversions",
        _id(),
        sa.Column("quote_id", sa.Uuid(), sa.ForeignKey("quotes.id"), nullable=False),
        _created_at(),
        sa.UniqueConstraint("quote_id", name="conversions_quote"),  # a price is used once
    )

    op.add_column(
        "ledger_entries", sa.Column("conversion_id", sa.Uuid(), sa.ForeignKey("conversions.id"))
    )
    op.drop_constraint("ledger_entries_type", "ledger_entries", type_="check")
    op.create_check_constraint("ledger_entries_type", "ledger_entries", NEW_TYPES)
    op.create_check_constraint(
        "ledger_entries_conversion",
        "ledger_entries",
        "(type IN ('convert_in', 'convert_out')) = (conversion_id IS NOT NULL)",
    )

    op.execute("GRANT SELECT ON fx_rates TO wallet_app")
    op.execute("GRANT SELECT, INSERT ON quotes, conversions TO wallet_app")


def downgrade() -> None:
    used = op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT FROM ledger_entries e JOIN wallets w ON w.id = e.wallet_id"
            " WHERE w.currency <> 'BRL' OR e.conversion_id IS NOT NULL)"
        )
    )
    if used:
        raise RuntimeError("There is money in other currencies: 0004 has no place for it.")

    op.drop_constraint("ledger_entries_conversion", "ledger_entries", type_="check")
    op.drop_constraint("ledger_entries_type", "ledger_entries", type_="check")
    op.create_check_constraint("ledger_entries_type", "ledger_entries", OLD_TYPES)
    op.drop_column("ledger_entries", "conversion_id")
    for table in ("conversions", "quotes", "fx_rates"):
        op.drop_table(table)
    op.drop_column("transfers", "brl_cents")
    op.drop_column("transfers", "currency")

    op.execute("DELETE FROM wallets WHERE user_id IS NULL OR currency <> 'BRL'")
    op.drop_index("wallets_house_currency", table_name="wallets")
    op.drop_constraint("wallets_person_or_house", "wallets", type_="check")
    op.drop_constraint("wallets_user_currency", "wallets", type_="unique")
    op.alter_column("wallets", "user_id", nullable=False)
    op.alter_column("wallets", "balance_cents", nullable=False)
    op.drop_column("wallets", "currency")
    op.create_unique_constraint("wallets_user_id_key", "wallets", ["user_id"])
