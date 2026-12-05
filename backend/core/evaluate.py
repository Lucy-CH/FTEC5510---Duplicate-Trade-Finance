from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from core.baseline import run_baseline
from core.tagger import latest_flag, screen_and_persist
from models import Application, GroundTruthLedger, TradeRecord


def _ledger_index(db: Session) -> dict[tuple[str, str], GroundTruthLedger]:
    rows = db.scalars(select(GroundTruthLedger)).all()
    return {(r.entity_type, r.entity_key): r for r in rows}


def truth_for_application(app: Application, records: list[TradeRecord], ledger: dict) -> list[str] | None:
    app_row = ledger.get(("application", app.app_id))
    if app_row is None:
        return None
    truth = []
    for record in records:
        rec_row = ledger.get(("record", record.record_id))
        if rec_row is None or rec_row.receivable_id != app_row.receivable_id:
            continue
        if record.record_id == app.app_id:  # never score an application against its own release
            continue
        if record.financing_status == "REGISTERED_ONLY" or (rec_row.outstanding or 0) > 0:
            truth.append(record.record_id)
    return truth


def _diff(pred: list[str], truth: list[str]) -> dict:
    pred_set, truth_set = set(pred), set(truth)
    return {
        "hit": sorted(pred_set & truth_set),
        "miss": sorted(truth_set - pred_set),
        "extra": sorted(pred_set - truth_set),
    }


def _metrics(cases: list[dict], key: str) -> dict:
    tp = fp = fn = 0
    evaluated = 0
    missed_cases = 0
    false_alarm_cases = 0
    for case in cases:
        block = case.get(key)
        if block is None:
            continue
        evaluated += 1
        tp += len(block["hit"])
        fp += len(block["extra"])
        fn += len(block["miss"])
        if block["miss"]:
            missed_cases += 1
        if block["extra"]:
            false_alarm_cases += 1
    if evaluated == 0:
        precision = recall = f1 = 0.0
    else:
        precision = tp / (tp + fp) if tp + fp else 1.0
        recall = tp / (tp + fn) if tp + fn else 1.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "evaluated_cases": evaluated,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "missed_cases": missed_cases,
        "false_alarm_cases": false_alarm_cases,
    }


def evaluate_all(db: Session, rerun_llm: bool = False) -> dict:
    records = list(db.scalars(select(TradeRecord).order_by(TradeRecord.record_id)))
    applications = list(db.scalars(select(Application).order_by(Application.app_id)))
    ledger = _ledger_index(db)
    cases: list[dict] = []

    for app in applications:
        truth = truth_for_application(app, records, ledger)
        if truth is None:
            continue
        baseline = run_baseline(app.invoice_dict(), records)
        flag = latest_flag(db, app)
        if rerun_llm:
            flag = screen_and_persist(db, app)
        llm_candidates = None
        llm_status = "unscreened"
        if flag is not None:
            llm_status = (flag.llm_result or {}).get("status") or "unknown"
            if llm_status == "ok":
                llm_candidates = [
                    c["id"]
                    for c in (flag.llm_result or {}).get("candidates", [])
                    if c["id"] != app.app_id
                ]
        baseline_pred = [rid for rid in baseline["hit_ids"] if rid != app.app_id]
        cases.append(
            {
                "app_id": app.app_id,
                "invoice": app.invoice_dict(),
                "status": app.status,
                "truth": truth,
                "baseline": _diff(baseline_pred, truth),
                "baseline_status": baseline["status"],
                "llm": _diff(llm_candidates, truth) if llm_candidates is not None else None,
                "llm_status": llm_status,
                "llm_predicted": llm_candidates,
            }
        )

    baseline_metrics = _metrics(cases, "baseline")
    llm_metrics = _metrics(cases, "llm")
    return {
        "baseline": {"label": "Baseline (SHA-256 + strict PART)", **baseline_metrics},
        "llm": {"label": "Baseline + LLM Agent", **llm_metrics},
        "cases": cases,
        "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
