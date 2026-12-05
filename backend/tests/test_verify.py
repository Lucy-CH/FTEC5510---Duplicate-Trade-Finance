from core.verify import verify_llm_output
from models import TradeRecord
from datetime import date
from decimal import Decimal


def record() -> TradeRecord:
    return TradeRecord(
        record_id="A-63", source_bank="Bank A", financing_status="FINANCED",
        invoice_number="SB-2317", seller="Seabrook Bearings Limited",
        buyer="Meridian Cold Stores Limited", amount=Decimal("52800.00"),
        currency="HKD", issue_date=date(2026, 10, 23),
    )


INVOICE = {"invoice_number": "SB-2317", "seller": "Seabrook Bearings Ltd (Kowloon Works)",
           "buyer": "Meridian Cold Stores Ltd c/o Vale Logistics", "amount": "52800.00",
           "currency": "HKD", "issue_date": "2026-10-23"}


def payload():
    return {
        "candidates": [
            {"id": "A-63", "reason": "Same invoice, amount, date; c/o is a receiving role.",
             "evidence": [
                 {"field": "invoice_number", "current": "SB-2317", "registered": "SB-2317"},
                 {"field": "buyer", "current": "Meridian Cold Stores Ltd c/o Vale Logistics",
                  "registered": "Meridian Cold Stores Limited"},
             ]}
        ],
        "contrast": {"id": "A-38", "reason": "Vale Logistics is the issuer on A-38."},
    }


def test_valid_payload_passes():
    result = verify_llm_output(payload(), INVOICE, {"A-63": record(), "A-38": record()})
    assert result["ok"], result["errors"]
    assert result["candidates"][0]["id"] == "A-63"


def test_altered_registered_evidence_fails():
    bad = payload()
    bad["candidates"][0]["evidence"][1]["registered"] = "Meridian Cold Stores Ltd"
    result = verify_llm_output(bad, INVOICE, {"A-63": record(), "A-38": record()})
    assert not result["ok"]
    assert any("registered" in e for e in result["errors"])


def test_altered_current_evidence_fails():
    bad = payload()
    bad["candidates"][0]["evidence"][0]["current"] = "SB-2317 "
    result = verify_llm_output(bad, INVOICE, {"A-63": record(), "A-38": record()})
    assert not result["ok"]


def test_unknown_and_duplicate_ids_fail():
    bad = payload()
    bad["candidates"].append(dict(bad["candidates"][0]))
    result = verify_llm_output(bad, INVOICE, {"A-63": record(), "A-38": record()})
    assert not result["ok"]

    bad2 = payload()
    bad2["candidates"][0]["id"] = "A-999"
    result = verify_llm_output(bad2, INVOICE, {"A-63": record(), "A-38": record()})
    assert not result["ok"]


def test_contrast_cannot_repeat_a_candidate():
    bad = payload()
    bad["contrast"] = {"id": "A-63", "reason": "same"}
    result = verify_llm_output(bad, INVOICE, {"A-63": record(), "A-38": record()})
    assert not result["ok"]


def test_empty_evidence_fails():
    bad = payload()
    bad["candidates"][0]["evidence"] = []
    result = verify_llm_output(bad, INVOICE, {"A-63": record(), "A-38": record()})
    assert not result["ok"]
