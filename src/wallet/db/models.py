"""SQLAlchemy models. The schema itself is owned by the Alembic migrations."""

from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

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
    __table_args__ = (CheckConstraint("balance_cents >= 0", name="wallets_balance_non_negative"),)
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    balance_cents: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (CheckConstraint("amount_cents > 0", name="transfers_amount_positive"),)
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    from_wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id"))
    to_wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id"))
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str | None] = mapped_column(String(140))
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(server_default=NOW)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint(
            "type IN ('deposit', 'transfer_in', 'transfer_out')", name="ledger_entries_type"
        ),
    )
    id: Mapped[UUID] = mapped_column(**UUID_PK)  # type: ignore[arg-type]
    wallet_id: Mapped[UUID] = mapped_column(ForeignKey("wallets.id"))
    type: Mapped[str] = mapped_column(String(12))
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    transfer_id: Mapped[UUID | None] = mapped_column(ForeignKey("transfers.id"))
    description: Mapped[str | None] = mapped_column(String(140))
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
