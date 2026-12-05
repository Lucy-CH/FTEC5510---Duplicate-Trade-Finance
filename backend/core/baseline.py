"""Left track: deterministic registry baseline (SHA-256 EXCT + strict PART)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from core.normalize import amount_equal, amount_str, fingerprint, identifier, iso_date, norm, sha256_text
from models import TradeRecord

STATUS_LABEL = {
    "DFIN": "Previously financed",
    "REDU": "Exact duplicate registered",
    "PDNG": "Further checks pending",
    "REGU": "No match",
}

# Simulated submitting institution (Bank B, Hong Kong). Matches AnyBICDec2014Identifier.
SUBMITTING_BIC = "BANKBHKHXXX"

# Order of the six invoice elements in the official-style matching_report.
REPORT_ELEMENTS = [
    ("invoice_number", "invoice_equal"),
    ("seller", "seller_equal"),
    ("buyer", "buyer_equal"),
    ("amount", "amount_equal"),
    ("currency", "currency_equal"),
    ("issue_date", "date_equal"),
]


def match_record(invoice: dict, record: TradeRecord) -> str | None:
    """Return EXCT, PART or None for one registry record."""
    record_inv = record.invoice_dict()
    if fingerprint(invoice) == record.sha256_fingerprint:
        return "EXCT"

    number = norm(invoice["invoice_number"]) == norm(record_inv["invoice_number"])
    seller = norm(invoice["seller"]) == norm(record_inv["seller"])
    buyer = norm(invoice["buyer"]) == norm(record_inv["buyer"])
    amount = amount_equal(invoice["amount"], record_inv["amount"])
    currency = norm(invoice["currency"]) == norm(record_inv["currency"])
    issue = iso_date(invoice["issue_date"]) == record_inv["issue_date"]

    if amount and currency and issue and ((number and (seller or buyer)) or (seller and buyer)):
        return "PART"
    return None


def _iso_datetime(moment: datetime | None) -> str:
    moment = moment or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def run_baseline(invoice: dict, records: Iterable[TradeRecord], now: datetime | None = None) -> dict:
    records = list(records)
    current_hash = fingerprint(invoice)
    hits: list[dict] = []
    checks: list[dict] = []

    for record in records:
        match = match_record(invoice, record)
        record_inv = record.invoice_dict()
        checks.append(
            {
                "record_id": record.record_id,
                "match": match,
                "fingerprint_equal": current_hash == record.sha256_fingerprint,
                "amount_equal": amount_equal(invoice["amount"], record_inv["amount"]),
                "currency_equal": norm(invoice["currency"]) == norm(record_inv["currency"]),
                "date_equal": iso_date(invoice["issue_date"]) == record_inv["issue_date"],
                "invoice_equal": norm(invoice["invoice_number"]) == norm(record_inv["invoice_number"]),
                "seller_equal": norm(invoice["seller"]) == norm(record_inv["seller"]),
                "buyer_equal": norm(invoice["buyer"]) == norm(record_inv["buyer"]),
            }
        )
        if match:
            hits.append(
                {
                    "record_id": record.record_id,
                    "match": match,
                    "financing_status": record.financing_status,
                    "source_bank": record.source_bank,
                }
            )

    exact = [h for h in hits if h["match"] == "EXCT"]
    partial = [h for h in hits if h["match"] == "PART"]
    if any(h["financing_status"] == "FINANCED" for h in exact):
        status = "DFIN"  # already financed by another institution
    elif exact:
        status = "REDU"  # registered, but an exact duplicate is also registered elsewhere
    elif partial:
        status = "PDNG"  # further checks ongoing
    else:
        status = "REGU"  # registered and unique in the network

    swift = _swift_receipts(invoice, current_hash, exact, partial, status, checks, now)
    return {
        "status": status,
        "status_label": STATUS_LABEL[status],
        "fingerprint": current_hash,
        "hits": hits,
        "hit_ids": [h["record_id"] for h in hits],
        "exact_ids": [h["record_id"] for h in exact],
        "partial_ids": [h["record_id"] for h in partial],
        "checks": checks,
        "swift": swift,
        "rule": "EXCT = identical SHA-256 over the six fields; PART = amount + currency + issue date equal "
        "and (full party pair equal OR invoice number with at least one party equal). "
        "Status: DFIN = exact hit already financed, REDU = exact hit registered only, "
        "PDNG = partial hit, REGU = unique.",
    }


def _swift_receipts(invoice, current_hash, exact, partial, status, checks, now=None) -> dict:
    """Simulated Trade Financing Validation receipts, shaped to the official OpenAPI 1.0.0 schemas.

    post             -> DataSetRegistration1DataSetsID
    status           -> DataSetStatus1 (InvoiceSummary inside RegisteredSupportingDocument)
    document_matches -> DuplicateDocumentResult with a ComparisonResult3 matching_report
    No counterparty invoice content is echoed back: only per-element MACH / NMAT verdicts.
    """
    stamp = _iso_datetime(now)
    request_id = identifier(sha256_text("request:" + current_hash))
    doc_id = identifier(sha256_text("doc:" + current_hash))
    dataset_id = identifier(sha256_text("dataset:" + current_hash))
    match_ids = {
        h["record_id"]: identifier(sha256_text("match:" + current_hash + ":" + h["record_id"]))
        for h in exact + partial
    }
    checks_by_id = {c["record_id"]: c for c in checks}

    doc = {
        "document_type": "CINV",
        "invoice_number": invoice["invoice_number"],
        "issue_date": iso_date(invoice["issue_date"]),
        "seller_identification": {"name": invoice["seller"]},
        "buyer_identification": {"name": invoice["buyer"]},
        "total_invoice_amount": {"currency": invoice["currency"], "amount": amount_str(invoice["amount"])},
    }
    post = {
        "method": "POST",
        "path": "/registrations",
        "http": 201,
        "body": {"request_identification": request_id},
    }
    query = {
        "method": "GET",
        "path": f"/status/{request_id}",
        "http": 200,
        "body": {
            "request_identification": request_id,
            "submitting_financial_institution_identification": SUBMITTING_BIC,
            "creation_date_time": stamp,
            "financing_validation_data_set_details": [
                {
                    "data_set_identification": dataset_id,
                    "data_set_validation_service": "REGI",
                    "financing_request_status": status,
                    "referred_documents": [
                        {
                            "document_summary": doc,
                            "registered_document_identification": doc_id,
                            "document_duplicate_matches": {
                                "exact_matches": [match_ids[h["record_id"]] for h in exact],
                                "partial_matches": [match_ids[h["record_id"]] for h in partial],
                            },
                        }
                    ],
                    "errors": [],
                }
            ],
        },
    }
    details = []
    for h in exact + partial:
        check = checks_by_id.get(h["record_id"], {})
        details.append(
            {
                "method": "GET",
                "path": f"/document-matches/{match_ids[h['record_id']]}",
                "http": 200,
                "body": {
                    "match_identification": match_ids[h["record_id"]],
                    "match_type": h["match"],
                    "matched_date_time": stamp,
                    "matching_report": [
                        {
                            "element_name": element,
                            "matching_status": "MACH" if check.get(flag) else "NMAT",
                        }
                        for element, flag in REPORT_ELEMENTS
                    ],
                },
            }
        )
    return {"post": post, "status": query, "document_matches": details}
