"""Embeddable tagging entry point shared by the API and the evaluation batch job."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.baseline import run_baseline
from core.llm_agent import screen_with_llm
from models import Application, ReviewFlag, TradeRecord

STATUS_LABEL = {
    "UNSCREENED": "Unscreened",
    "NEEDS_REVIEW": "Needs review",
    "READY_TO_REGISTER": "Ready to register",
    "DECLINED": "Declined",
    "REGISTERED": "Registered",
    "REGISTRY_REVIEW": "Registry review",
    "ALREADY_FINANCED": "Already financed",
}


def derive_status(baseline: dict, llm: dict) -> str:
    if baseline["status"] == "DFIN":
        return "ALREADY_FINANCED"
    if baseline["status"] in {"PDNG", "REDU"}:
        return "REGISTRY_REVIEW"
    if llm.get("status") == "ok" and llm.get("candidates"):
        return "NEEDS_REVIEW"
    if llm.get("status") == "ok":
        return "READY_TO_REGISTER"
    # No trustworthy LLM result: force a human look rather than auto-clearing.
    return "NEEDS_REVIEW"


def tag_invoice(invoice: dict, db: Session) -> dict:
    """Baseline + LLM agent + verification for one invoice. Pure computation, no persistence."""
    records = list(db.scalars(select(TradeRecord).order_by(TradeRecord.record_id)))
    baseline = run_baseline(invoice, records)
    llm = screen_with_llm(invoice)
    return {
        "baseline": baseline,
        "llm": llm,
        "tool_calls": llm.get("tool_calls", []),
        "verification": llm.get("verification"),
        "verdict_status": derive_status(baseline, llm),
        "screened_at": datetime.now(timezone.utc).isoformat(),
    }


def screen_and_persist(db: Session, application: Application) -> ReviewFlag:
    report = tag_invoice(application.invoice_dict(), db)
    flag = ReviewFlag(
        application_id=application.id,
        baseline_result=report["baseline"],
        llm_result={
            "status": report["llm"].get("status"),
            "model": report["llm"].get("model"),
            "candidates": report["llm"].get("candidates", []),
            "contrast": report["llm"].get("contrast"),
            "rounds": report["llm"].get("rounds"),
            "errors": report["llm"].get("errors", []),
            "usage": report["llm"].get("usage"),
            "raw_output": report["llm"].get("raw_output"),
            "reasoning_trace": report["llm"].get("reasoning_trace", []),
        },
        tool_calls=report["tool_calls"],
        verification=report["verification"],
        verdict_status=report["verdict_status"],
    )
    db.add(flag)
    application.status = report["verdict_status"]
    db.commit()
    db.refresh(flag)
    return flag


def latest_flag(db: Session, application: Application) -> ReviewFlag | None:
    return db.scalars(
        select(ReviewFlag)
        .where(ReviewFlag.application_id == application.id)
        .order_by(ReviewFlag.created_at.desc(), ReviewFlag.id.desc())
    ).first()


def flag_payload(flag: ReviewFlag | None) -> dict | None:
    if flag is None:
        return None
    return {
        "id": flag.id,
        "baseline": flag.baseline_result,
        "llm": flag.llm_result,
        "tool_calls": flag.tool_calls,
        "verification": flag.verification,
        "verdict_status": flag.verdict_status,
        "created_at": flag.created_at.isoformat() if flag.created_at else None,
        "human_decision": flag.human_decision,
        "human_reason": flag.human_reason,
        "decided_at": flag.decided_at.isoformat() if flag.decided_at else None,
    }
