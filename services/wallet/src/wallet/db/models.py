"""SQLAlchemy models. The schema itself is owned by the Alembic migrations."""

from datetime import date, datetime
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from wallet.core.money import Currency

UUID_PK = {"primary_key": True, "server_default": text("gen_random_uuid()")}
NOW = text("clock_timestamp()")


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {datetime: DateTime(timezone=True)}


class User(Base):
    __tablename__ = "users"
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class Key(Base):
    __tablename__ = "keys"
    __table_args__ = (CheckConstraint("type IN ('email', 'alias')", name="keys_type"),)
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(5))
    value: Mapped[str] = mapped_column(String(320), unique=True)


class Wallet(Base):
    __tablename__ = "wallets"
    __table_args__ = (
        CheckConstraint("balance_cents >= 0", name="wallets_balance_non_negative"),
        CheckConstraint(
            "(user_id IS NULL) = (balance_cents IS NULL)", name="wallets_person_or_house"
        ),
        UniqueConstraint("user_id", "currency", name="wallets_user_currency"),
        Index(
            "wallets_house_currency",
            "currency",
            unique=True,
            postgresql_where=text("user_id IS NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    # Both are null in the three wallets of the house, which are only ever read by id.
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    balance_cents: Mapped[int] = mapped_column(BigInteger, server_default=text("0"), nullable=True)
    currency: Mapped[Currency] = mapped_column(String(3), server_default="BRL")


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (
        CheckConstraint("amount_cents > 0", name="transfers_amount_positive"),
        Index("transfers_sender_day", "from_wallet_id", "business_date"),
    )
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    from_wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id"))
    to_wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id"))
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str | None] = mapped_column(String(140))
    status: Mapped[str] = mapped_column(String(20))
    business_date: Mapped[date] = mapped_column(Date)
    currency: Mapped[Currency] = mapped_column(String(3), server_default="BRL")
    # What the daily limit counts: the value in reais when it was sent, rounded up.
    brl_cents: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "key", name="idempotency_keys_user_key"),
        CheckConstraint("status IN ('processing', 'completed')", name="idempotency_keys_status"),
    )
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20))
    lease_id: Mapped[UUID]
    response_status: Mapped[int | None]
    # JSON, not JSONB: keeps key order so replays are byte-identical.
    response_body: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    locked_until: Mapped[datetime]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint(
            "type IN ('deposit', 'transfer_in', 'transfer_out', 'convert_in', 'convert_out')",
            name="ledger_entries_type",
        ),
        CheckConstraint(
            "(type IN ('convert_in', 'convert_out')) = (conversion_id IS NOT NULL)",
            name="ledger_entries_conversion",
        ),
    )
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id"))
    type: Mapped[str] = mapped_column(String(12))
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    transfer_id: Mapped[UUID | None] = mapped_column(ForeignKey("transfers.id"))
    conversion_id: Mapped[UUID | None] = mapped_column(ForeignKey("conversions.id"))
    description: Mapped[str | None] = mapped_column(String(140))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class FxRate(Base):
    """Append only, and only by the owner. The current one is the newest already valid."""

    __tablename__ = "fx_rates"
    __table_args__ = (
        UniqueConstraint("currency", "valid_from", name="fx_rates_currency_from"),
        CheckConstraint("brl_micros > 0", name="fx_rates_positive"),
        CheckConstraint("currency <> 'BRL' OR brl_micros = 1000000", name="fx_rates_real"),
    )
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    currency: Mapped[Currency] = mapped_column(String(3))
    brl_micros: Mapped[int] = mapped_column(BigInteger)
    valid_from: Mapped[datetime]


class Quote(Base):
    __tablename__ = "quotes"
    __table_args__ = (
        CheckConstraint("from_currency <> to_currency", name="quotes_two_currencies"),
        CheckConstraint("from_cents > 0 AND to_cents > 0", name="quotes_positive"),
        CheckConstraint(
            "from_cents::numeric * rate_from = to_cents::numeric * rate_to + remainder"
            " AND remainder >= 0 AND remainder < rate_to",
            name="quotes_adds_up",
        ),
    )
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    from_currency: Mapped[Currency] = mapped_column(String(3))
    to_currency: Mapped[Currency] = mapped_column(String(3))
    from_cents: Mapped[int] = mapped_column(BigInteger)
    to_cents: Mapped[int] = mapped_column(BigInteger)
    rate_from: Mapped[int] = mapped_column(BigInteger)
    rate_to: Mapped[int] = mapped_column(BigInteger)
    remainder: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)
    expires_at: Mapped[datetime]


class Conversion(Base):
    __tablename__ = "conversions"
    __table_args__ = (UniqueConstraint("quote_id", name="conversions_quote"),)
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    quote_id: Mapped[UUID] = mapped_column(ForeignKey("quotes.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    family_id: Mapped[UUID]
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("refresh_tokens.id"))
    revoked_at: Mapped[datetime | None]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class RateLimit(Base):
    __tablename__ = "rate_limits"
    bucket: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime]
    count: Mapped[int]
