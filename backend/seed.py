from __future__ import annotations

from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.orm import Session

from core.normalize import fingerprint, norm
from models import Application, GroundTruthLedger, ReviewFlag, TradeRecord
from seed_data import APPLICATIONS, HISTORY


def _insert_history(session: Session) -> None:
    for row in HISTORY:
        inv = row["invoice"]
        session.add(
            TradeRecord(
                record_id=row["record_id"],
                source_bank="Bank A",
                financing_status="FINANCED",
                invoice_number=inv["invoice_number"],
                seller=inv["seller"],
                buyer=inv["buyer"],
                amount=Decimal(inv["amount"]),
                currency=inv["currency"],
                issue_date=inv["issue_date"],
                norm_invoice_number=norm(inv["invoice_number"]),
                norm_seller=norm(inv["seller"]),
                norm_buyer=norm(inv["buyer"]),
                sha256_fingerprint=fingerprint(inv),
            )
        )
        session.add(
            GroundTruthLedger(
                entity_type="record",
                entity_key=row["record_id"],
                receivable_id=row["receivable"],
                delivery_note=row["delivery"],
                outstanding=Decimal(row["outstanding"]),
            )
        )


def _insert_applications(session: Session) -> None:
    for row in APPLICATIONS:
        inv = row["invoice"]
        session.add(
            Application(
                app_id=row["app_id"],
                invoice_number=inv["invoice_number"],
                seller=inv["seller"],
                buyer=inv["buyer"],
                amount=Decimal(inv["amount"]),
                currency=inv["currency"],
                issue_date=inv["issue_date"],
                status="UNSCREENED",
                is_custom=False,
            )
        )
        session.add(
            GroundTruthLedger(
                entity_type="application",
                entity_key=row["app_id"],
                receivable_id=row["receivable"],
                delivery_note=row["delivery"],
                outstanding=Decimal(inv["amount"]),
            )
        )


def reset_database(session: Session) -> None:
    """Idempotent reset to the seed snapshot."""
    session.execute(delete(ReviewFlag))
    session.execute(delete(GroundTruthLedger))
    session.execute(delete(TradeRecord))
    session.execute(delete(Application))
    session.flush()
    _insert_history(session)
    _insert_applications(session)
    session.commit()


def seed_if_empty(session: Session) -> None:
    if session.query(TradeRecord).count() == 0 and session.query(Application).count() == 0:
        reset_database(session)
