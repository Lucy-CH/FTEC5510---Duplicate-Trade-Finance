from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# JSONB on PostgreSQL, plain JSON on SQLite (used by the test-suite).
JSONType = JSONB().with_variant(JSON(), "sqlite")


class Base(DeclarativeBase):
    pass


class TradeRecord(Base):
    """Registry of invoices: Bank A financed records plus Bank B released records."""

    __tablename__ = "trade_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    source_bank: Mapped[str] = mapped_column(String(16), index=True)
    financing_status: Mapped[str] = mapped_column(String(24), default="FINANCED")

    invoice_number: Mapped[str] = mapped_column(String(128))
    seller: Mapped[str] = mapped_column(String(256))
    buyer: Mapped[str] = mapped_column(String(256))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    issue_date: Mapped[date] = mapped_column(Date)

    norm_invoice_number: Mapped[str] = mapped_column(String(160), index=True)
    norm_seller: Mapped[str] = mapped_column(String(320), index=True)
    norm_buyer: Mapped[str] = mapped_column(String(320), index=True)
    sha256_fingerprint: Mapped[str] = mapped_column(String(64), index=True)

    registered_by_application: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def invoice_dict(self) -> dict:
        return {
            "invoice_number": self.invoice_number,
            "seller": self.seller,
            "buyer": self.buyer,
            "amount": f"{self.amount:.2f}",
            "currency": self.currency,
            "issue_date": self.issue_date.isoformat(),
        }

    def as_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "source_bank": self.source_bank,
            "financing_status": self.financing_status,
            "invoice": self.invoice_dict(),
            "normalized": {
                "invoice_number": self.norm_invoice_number,
                "seller": self.norm_seller,
                "buyer": self.norm_buyer,
            },
            "sha256_fingerprint": self.sha256_fingerprint,
            "registered_by_application": self.registered_by_application,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Application(Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    app_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    invoice_number: Mapped[str] = mapped_column(String(128))
    seller: Mapped[str] = mapped_column(String(256))
    buyer: Mapped[str] = mapped_column(String(256))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3))
    issue_date: Mapped[date] = mapped_column(Date)

    status: Mapped[str] = mapped_column(String(24), default="UNSCREENED", index=True)
    is_custom: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    flags: Mapped[list["ReviewFlag"]] = relationship(back_populates="application", cascade="all, delete-orphan")

    def invoice_dict(self) -> dict:
        return {
            "invoice_number": self.invoice_number,
            "seller": self.seller,
            "buyer": self.buyer,
            "amount": f"{self.amount:.2f}",
            "currency": self.currency,
            "issue_date": self.issue_date.isoformat(),
        }


class ReviewFlag(Base):
    """One screening run: baseline, LLM output, tool trace, verification and human decision."""

    __tablename__ = "review_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    baseline_result: Mapped[dict] = mapped_column(JSONType)
    llm_result: Mapped[dict] = mapped_column(JSONType)
    tool_calls: Mapped[list] = mapped_column(JSONType)
    verification: Mapped[dict] = mapped_column(JSONType)
    verdict_status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    human_decision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    human_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    application: Mapped[Application] = relationship(back_populates="flags")


class GroundTruthLedger(Base):
    """Hidden evaluation ledger. Never exposed through the LLM SQL tools or the API."""

    __tablename__ = "ground_truth_ledger"
    __table_args__ = (UniqueConstraint("entity_type", "entity_key", name="uq_ledger_entity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(16))  # "record" | "application"
    entity_key: Mapped[str] = mapped_column(String(32), index=True)
    receivable_id: Mapped[str] = mapped_column(String(32), index=True)
    delivery_note: Mapped[str] = mapped_column(String(32))
    outstanding: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
