"""Deterministic anti-hallucination checks (port of the prototype's assertAnswer())."""

from __future__ import annotations

from core.normalize import amount_str

FIELDS = {"invoice_number", "seller", "buyer", "amount", "currency", "issue_date"}


def _expected(field: str, invoice: dict) -> str:
    if field == "amount":
        return amount_str(invoice["amount"])
    if field == "issue_date":
        return str(invoice["issue_date"])[:10]
    return str(invoice[field])


def verify_llm_output(payload: dict | None, invoice: dict, records_by_id: dict) -> dict:
    """Check every candidate id and every quoted evidence value against the database.

    Returns {"ok": bool, "errors": [...], "candidates": [...], "contrast": ...}.
    """
    errors: list[str] = []
    if not isinstance(payload, dict):
        return {"ok": False, "errors": ["Output is not a JSON object."], "candidates": [], "contrast": None}

    candidates = payload.get("candidates", [])
    if not isinstance(candidates, list):
        return {"ok": False, "errors": ["'candidates' must be an array."], "candidates": [], "contrast": None}

    clean: list[dict] = []
    seen: set[str] = set()
    for index, cand in enumerate(candidates):
        if not isinstance(cand, dict):
            errors.append(f"Candidate #{index + 1} is not an object.")
            continue
        cid = cand.get("id")
        if cid not in records_by_id:
            errors.append(f"Candidate id {cid!r} does not exist in trade_records.")
            continue
        if cid in seen:
            errors.append(f"Candidate id {cid!r} is duplicated.")
            continue
        evidence = cand.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            errors.append(f"Candidate {cid}: evidence must be a non-empty array.")
            continue
        seen.add(cid)
        record = records_by_id[cid]
        registered = record.invoice_dict()
        clean_evidence = []
        for ev in evidence:
            if not isinstance(ev, dict):
                errors.append(f"Candidate {cid}: evidence entry is not an object.")
                continue
            field = ev.get("field")
            if field not in FIELDS:
                errors.append(f"Candidate {cid}: unknown evidence field {field!r}.")
                continue
            expected_current = _expected(field, invoice)
            expected_registered = _expected(field, registered)
            if str(ev.get("current")) != expected_current:
                errors.append(
                    f"Candidate {cid} field {field}: current {ev.get('current')!r} does not match the "
                    f"application value {expected_current!r}."
                )
            if str(ev.get("registered")) != expected_registered:
                errors.append(
                    f"Candidate {cid} field {field}: registered {ev.get('registered')!r} does not match "
                    f"{record.record_id} value {expected_registered!r}."
                )
            if str(ev.get("current")) == expected_current and str(ev.get("registered")) == expected_registered:
                clean_evidence.append(
                    {"field": field, "current": expected_current, "registered": expected_registered}
                )
        if not (isinstance(cand.get("reason"), str) and cand["reason"].strip()):
            errors.append(f"Candidate {cid}: reason is empty.")
            continue
        clean.append({"id": cid, "reason": cand["reason"].strip(), "evidence": clean_evidence})

    contrast = payload.get("contrast")
    clean_contrast = None
    if contrast is not None:
        if not isinstance(contrast, dict):
            errors.append("'contrast' must be an object or null.")
        else:
            cid = contrast.get("id")
            if cid not in records_by_id:
                errors.append(f"Contrast id {cid!r} does not exist in trade_records.")
            elif cid in seen:
                errors.append(f"Contrast id {cid!r} is also listed as a candidate.")
            elif not (isinstance(contrast.get("reason"), str) and contrast["reason"].strip()):
                errors.append("Contrast reason is empty.")
            else:
                clean_contrast = {"id": cid, "reason": contrast["reason"].strip()}

    return {
        "ok": not errors,
        "errors": errors,
        "candidates": clean if not errors else [],
        "contrast": clean_contrast if not errors else None,
    }
