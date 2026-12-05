from __future__ import annotations

import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import settings
from core.baseline import run_baseline
from core.evaluate import evaluate_all
from core.normalize import fingerprint, norm
from core.tagger import STATUS_LABEL, flag_payload, latest_flag, screen_and_persist
from db import SessionLocal, get_db, init_db
from models import Application, GroundTruthLedger, ReviewFlag, TradeRecord
from schemas import ApplicationCreate, DecisionInput, EvaluateRequest
from seed import reset_database, seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.auto_seed:
        with SessionLocal() as db:
            seed_if_empty(db)
    yield


app = FastAPI(title="FTEC5510 Duplicate Financing Screener", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- helpers ---------------------------------------------------------------
def _get_application(db: Session, app_id: str) -> Application:
    application = db.scalar(select(Application).where(Application.app_id == app_id))
    if application is None:
        raise HTTPException(status_code=404, detail=f"Application {app_id} not found.")
    return application


def _app_summary(application: Application, flag: ReviewFlag | None) -> dict:
    llm = (flag.llm_result if flag else None) or {}
    baseline = (flag.baseline_result if flag else None) or {}
    return {
        "app_id": application.app_id,
        "invoice": application.invoice_dict(),
        "status": application.status,
        "status_label": STATUS_LABEL.get(application.status, application.status),
        "is_custom": application.is_custom,
        "created_at": application.created_at.isoformat() if application.created_at else None,
        "updated_at": application.updated_at.isoformat() if application.updated_at else None,
        "screened": flag is not None,
        "baseline_status": baseline.get("status"),
        "llm_status": llm.get("status"),
        "candidate_count": len(llm.get("candidates") or []),
        "decision": flag.human_decision if flag else None,
        "decision_reason": flag.human_reason if flag else None,
        "flag_id": flag.id if flag else None,
        "flag_created_at": flag.created_at.isoformat() if flag and flag.created_at else None,
    }


def _record_payload(record: TradeRecord) -> dict:
    return record.as_dict()


# --- system ----------------------------------------------------------------
@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    return {
        "status": "ok",
        "database": db.execute(select(func.count()).select_from(TradeRecord)).scalar_one() is not None,
        "applications": db.execute(select(func.count()).select_from(Application)).scalar_one(),
        "records": db.execute(select(func.count()).select_from(TradeRecord)).scalar_one(),
    }


@app.get("/api/config")
def config():
    return {
        "llm_configured": settings.llm_configured,
        "llm_model": settings.llm_model,
        "llm_base_url": settings.llm_base_url,
        "max_tool_rounds": settings.llm_max_tool_rounds,
        "readonly_role": bool(settings.llm_readonly_database_url),
    }


# --- applications -----------------------------------------------------------
@app.get("/api/applications")
def list_applications(db: Session = Depends(get_db)):
    applications = list(db.scalars(select(Application).order_by(Application.app_id)))
    items = []
    for application in applications:
        items.append(_app_summary(application, latest_flag(db, application)))
    return {"applications": items}


@app.post("/api/applications", status_code=201)
def create_application(payload: ApplicationCreate, db: Session = Depends(get_db)):
    invoice = payload.to_invoice()
    existing = list(db.scalars(select(Application.app_id)))
    numbers = [int(m.group(1)) for a in existing if (m := re.match(r"^B-(\d+)$", a))]
    next_id = f"B-{(max(numbers) + 1) if numbers else 701}"
    application = Application(
        app_id=next_id,
        invoice_number=invoice.invoice_number,
        seller=invoice.seller,
        buyer=invoice.buyer,
        amount=invoice.amount,
        currency=invoice.currency,
        issue_date=invoice.issue_date,
        status="UNSCREENED",
        is_custom=True,
    )
    db.add(application)
    db.commit()
    db.refresh(application)
    return _app_summary(application, None)


@app.get("/api/applications/{app_id}")
def get_application(app_id: str, db: Session = Depends(get_db)):
    application = _get_application(db, app_id)
    flags = list(
        db.scalars(
            select(ReviewFlag)
            .where(ReviewFlag.application_id == application.id)
            .order_by(ReviewFlag.created_at.desc(), ReviewFlag.id.desc())
        )
    )
    return {
        "application": _app_summary(application, flags[0] if flags else None),
        "latest_flag": flag_payload(flags[0] if flags else None),
        "screening_runs": len(flags),
    }


@app.post("/api/applications/{app_id}/screen")
def screen_application(app_id: str, db: Session = Depends(get_db)):
    application = _get_application(db, app_id)
    flag = screen_and_persist(db, application)
    db.refresh(application)
    return {"application": _app_summary(application, flag), "report": flag_payload(flag)}


@app.post("/api/applications/{app_id}/decision")
def decide(app_id: str, payload: DecisionInput, db: Session = Depends(get_db)):
    application = _get_application(db, app_id)
    flag = latest_flag(db, application)
    if flag is None:
        raise HTTPException(status_code=409, detail="Screen the application before recording a decision.")

    release_allowed = {"NEEDS_REVIEW", "READY_TO_REGISTER", "REGISTRY_REVIEW"}
    stop_allowed = release_allowed | {"ALREADY_FINANCED"}

    if payload.action == "release":
        if application.status not in release_allowed:
            raise HTTPException(
                status_code=409,
                detail=f"Release is not permitted from status {application.status}.",
            )
        if db.scalar(select(TradeRecord).where(TradeRecord.record_id == application.app_id)):
            raise HTTPException(status_code=409, detail=f"Record {application.app_id} already exists.")
        invoice = application.invoice_dict()
        db.add(
            TradeRecord(
                record_id=application.app_id,
                source_bank="Bank B",
                financing_status="REGISTERED_ONLY",
                invoice_number=application.invoice_number,
                seller=application.seller,
                buyer=application.buyer,
                amount=application.amount,
                currency=application.currency,
                issue_date=application.issue_date,
                norm_invoice_number=norm(application.invoice_number),
                norm_seller=norm(application.seller),
                norm_buyer=norm(application.buyer),
                sha256_fingerprint=fingerprint(invoice),
                registered_by_application=application.app_id,
            )
        )
        # Mirror the hidden receivable link so cross-case screening can score the new record.
        app_ledger = db.scalar(
            select(GroundTruthLedger).where(
                GroundTruthLedger.entity_type == "application",
                GroundTruthLedger.entity_key == application.app_id,
            )
        )
        if app_ledger and not db.scalar(
            select(GroundTruthLedger).where(
                GroundTruthLedger.entity_type == "record",
                GroundTruthLedger.entity_key == application.app_id,
            )
        ):
            db.add(
                GroundTruthLedger(
                    entity_type="record",
                    entity_key=application.app_id,
                    receivable_id=app_ledger.receivable_id,
                    delivery_note=app_ledger.delivery_note,
                    outstanding=None,
                )
            )
        application.status = "REGISTERED"
    else:
        if application.status not in stop_allowed:
            raise HTTPException(
                status_code=409,
                detail=f"Decline is not permitted from status {application.status}.",
            )
        application.status = "DECLINED"

    flag.human_decision = payload.action
    flag.human_reason = payload.reason
    flag.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(application)
    db.refresh(flag)
    return {"application": _app_summary(application, flag), "report": flag_payload(flag)}


@app.post("/api/applications/{app_id}/reopen")
def reopen(app_id: str, db: Session = Depends(get_db)):
    application = _get_application(db, app_id)
    if application.status == "REGISTERED":
        record = db.scalar(
            select(TradeRecord).where(TradeRecord.registered_by_application == application.app_id)
        )
        if record is not None:
            db.delete(record)
            ledger_row = db.scalar(
                select(GroundTruthLedger).where(
                    GroundTruthLedger.entity_type == "record",
                    GroundTruthLedger.entity_key == record.record_id,
                )
            )
            if ledger_row is not None:
                db.delete(ledger_row)
    flag = latest_flag(db, application)
    if flag is not None:
        flag.human_decision = None
        flag.human_reason = None
        flag.decided_at = None
    application.status = "UNSCREENED"
    db.commit()
    db.refresh(application)
    return _app_summary(application, latest_flag(db, application))


@app.get("/api/applications/{app_id}/export")
def export_report(app_id: str, db: Session = Depends(get_db)):
    application = _get_application(db, app_id)
    flags = list(
        db.scalars(
            select(ReviewFlag)
            .where(ReviewFlag.application_id == application.id)
            .order_by(ReviewFlag.created_at.asc(), ReviewFlag.id.asc())
        )
    )
    records = list(db.scalars(select(TradeRecord).order_by(TradeRecord.record_id)))
    return {
        "report_type": "duplicate_financing_screening_audit",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "application": _app_summary(application, flags[-1] if flags else None),
        "live_baseline": run_baseline(application.invoice_dict(), records),
        "screening_runs": [flag_payload(f) for f in flags],
        "registry_snapshot": [_record_payload(r) for r in records],
        "note": "Ground-truth ledger is excluded from audit exports by design.",
    }


# --- registry ---------------------------------------------------------------
@app.get("/api/records")
def list_records(db: Session = Depends(get_db)):
    records = list(db.scalars(select(TradeRecord).order_by(TradeRecord.source_bank, TradeRecord.record_id)))
    return {"records": [_record_payload(r) for r in records], "count": len(records)}


# --- evaluation & reset -----------------------------------------------------
@app.post("/api/evaluate")
def evaluate(payload: EvaluateRequest | None = None, db: Session = Depends(get_db)):
    rerun = bool(payload and payload.rerun_llm)
    return evaluate_all(db, rerun_llm=rerun)


@app.post("/api/reset")
def reset(db: Session = Depends(get_db)):
    reset_database(db)
    return {"status": "reset", "applications": db.scalar(select(func.count()).select_from(Application))}
