"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-05 00:00:00 UTC

Baseline for the four FTEC5510 tables: trade_records, applications, review_flags and
ground_truth_ledger. Matches models.Base.metadata exactly so `alembic check` reports no drift.
"""

from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON_TYPE = postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")

# Best-effort least-privilege grants for the LLM SQL-tool role (created by the Docker init
# script). Skipped silently when the role does not exist, e.g. on SQLite or a bare Postgres.
READONLY_GRANTS = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'llm_readonly') THEN
    GRANT USAGE ON SCHEMA public TO llm_readonly;
    GRANT SELECT ON public.trade_records TO llm_readonly;
    REVOKE ALL ON public.applications FROM llm_readonly;
    REVOKE ALL ON public.review_flags FROM llm_readonly;
    REVOKE ALL ON public.ground_truth_ledger FROM llm_readonly;
  END IF;
END
$$;
"""


def upgrade() -> None:
    op.create_table(
        "trade_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("record_id", sa.String(length=32), nullable=False),
        sa.Column("source_bank", sa.String(length=16), nullable=False),
        sa.Column("financing_status", sa.String(length=24), nullable=False),
        sa.Column("invoice_number", sa.String(length=128), nullable=False),
        sa.Column("seller", sa.String(length=256), nullable=False),
        sa.Column("buyer", sa.String(length=256), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("norm_invoice_number", sa.String(length=160), nullable=False),
        sa.Column("norm_seller", sa.String(length=320), nullable=False),
        sa.Column("norm_buyer", sa.String(length=320), nullable=False),
        sa.Column("sha256_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("registered_by_application", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_trade_records_record_id"), "trade_records", ["record_id"], unique=True)
    op.create_index(op.f("ix_trade_records_source_bank"), "trade_records", ["source_bank"], unique=False)
    op.create_index(op.f("ix_trade_records_norm_invoice_number"), "trade_records", ["norm_invoice_number"], unique=False)
    op.create_index(op.f("ix_trade_records_norm_seller"), "trade_records", ["norm_seller"], unique=False)
    op.create_index(op.f("ix_trade_records_norm_buyer"), "trade_records", ["norm_buyer"], unique=False)
    op.create_index(op.f("ix_trade_records_sha256_fingerprint"), "trade_records", ["sha256_fingerprint"], unique=False)

    op.create_table(
        "applications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("app_id", sa.String(length=32), nullable=False),
        sa.Column("invoice_number", sa.String(length=128), nullable=False),
        sa.Column("seller", sa.String(length=256), nullable=False),
        sa.Column("buyer", sa.String(length=256), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("is_custom", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_applications_app_id"), "applications", ["app_id"], unique=True)
    op.create_index(op.f("ix_applications_status"), "applications", ["status"], unique=False)

    op.create_table(
        "review_flags",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("application_id", sa.Integer(), nullable=False),
        sa.Column("baseline_result", JSON_TYPE, nullable=False),
        sa.Column("llm_result", JSON_TYPE, nullable=False),
        sa.Column("tool_calls", JSON_TYPE, nullable=False),
        sa.Column("verification", JSON_TYPE, nullable=False),
        sa.Column("verdict_status", sa.String(length=24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("human_decision", sa.String(length=16), nullable=True),
        sa.Column("human_reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["application_id"], ["applications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_review_flags_application_id"), "review_flags", ["application_id"], unique=False)

    op.create_table(
        "ground_truth_ledger",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entity_type", sa.String(length=16), nullable=False),
        sa.Column("entity_key", sa.String(length=32), nullable=False),
        sa.Column("receivable_id", sa.String(length=32), nullable=False),
        sa.Column("delivery_note", sa.String(length=32), nullable=False),
        sa.Column("outstanding", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entity_type", "entity_key", name="uq_ledger_entity"),
    )
    op.create_index(op.f("ix_ground_truth_ledger_entity_key"), "ground_truth_ledger", ["entity_key"], unique=False)
    op.create_index(op.f("ix_ground_truth_ledger_receivable_id"), "ground_truth_ledger", ["receivable_id"], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        op.execute(READONLY_GRANTS)


def downgrade() -> None:
    op.drop_index(op.f("ix_ground_truth_ledger_receivable_id"), table_name="ground_truth_ledger")
    op.drop_index(op.f("ix_ground_truth_ledger_entity_key"), table_name="ground_truth_ledger")
    op.drop_table("ground_truth_ledger")

    op.drop_index(op.f("ix_review_flags_application_id"), table_name="review_flags")
    op.drop_table("review_flags")

    op.drop_index(op.f("ix_applications_status"), table_name="applications")
    op.drop_index(op.f("ix_applications_app_id"), table_name="applications")
    op.drop_table("applications")

    op.drop_index(op.f("ix_trade_records_sha256_fingerprint"), table_name="trade_records")
    op.drop_index(op.f("ix_trade_records_norm_buyer"), table_name="trade_records")
    op.drop_index(op.f("ix_trade_records_norm_seller"), table_name="trade_records")
    op.drop_index(op.f("ix_trade_records_norm_invoice_number"), table_name="trade_records")
    op.drop_index(op.f("ix_trade_records_source_bank"), table_name="trade_records")
    op.drop_index(op.f("ix_trade_records_record_id"), table_name="trade_records")
    op.drop_table("trade_records")
