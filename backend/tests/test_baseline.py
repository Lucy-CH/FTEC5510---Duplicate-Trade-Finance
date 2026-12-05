import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from jsonschema import Draft7Validator, FormatChecker

from core.baseline import match_record, run_baseline
from core.normalize import fingerprint, norm
from models import TradeRecord
from seed_data import HISTORY


def make_record(row: dict) -> TradeRecord:
    inv = row["invoice"]
    return TradeRecord(
        record_id=row["record_id"],
        source_bank="Bank A",
        financing_status="FINANCED",
        invoice_number=inv["invoice_number"],
        seller=inv["seller"],
        buyer=inv["buyer"],
        amount=Decimal(inv["amount"]),
        currency=inv["currency"],
        issue_date=date.fromisoformat(inv["issue_date"]),
        norm_invoice_number=norm(inv["invoice_number"]),
        norm_seller=norm(inv["seller"]),
        norm_buyer=norm(inv["buyer"]),
        sha256_fingerprint=fingerprint(inv),
    )


RECORDS = [make_record(r) for r in HISTORY]
BY_ID = {r.record_id: r for r in RECORDS}
FIXED_NOW = datetime(2026, 12, 5, 4, 30, 0, tzinfo=timezone.utc)


def test_exact_hash_match_is_dfine():
    invoice = {"invoice_number": "SP-1158", "seller": "青嶺泵業有限公司", "buyer": "海岸供水有限公司",
               "amount": "29400.00", "currency": "HKD", "issue_date": "2026-10-12"}
    result = run_baseline(invoice, RECORDS)
    assert result["status"] == "DFIN"
    assert result["exact_ids"] == ["A-84"]
    assert match_record(invoice, BY_ID["A-84"]) == "EXCT"


def test_amount_formatting_does_not_break_exact_hash():
    invoice = {"invoice_number": "SP-1158", "seller": "青嶺泵業有限公司", "buyer": "海岸供水有限公司",
               "amount": "29400", "currency": "hkd", "issue_date": "2026-10-12"}
    assert match_record(invoice, BY_ID["A-84"]) == "EXCT"


def test_partial_match_with_shared_invoice_number_and_buyer():
    # B-710: "Ltd" vs "Limited" defeats full-party equality, but the invoice number,
    # buyer, amount and date line up, which is exactly the strict PART rule.
    invoice = {"invoice_number": "LTX-2640", "seller": "Tideway Textiles Ltd",
               "buyer": "Island Linen Limited", "amount": "76200.00", "currency": "HKD",
               "issue_date": "2026-10-19"}
    assert match_record(invoice, BY_ID["A-87"]) == "PART"
    result = run_baseline(invoice, RECORDS)
    assert result["status"] == "PDNG"
    assert result["hit_ids"] == ["A-87"]


def test_translated_names_defeat_the_strict_partial_rule():
    # B-702: same invoice number, amount and date as A-44/A-25, but the Chinese names
    # are translated, so the normalization-based baseline sees no party match.
    invoice = {"invoice_number": "INV-5472", "seller": "East Bridge Survey Equipment Limited",
               "buyer": "Coastal Water Supply Limited", "amount": "86400.00", "currency": "HKD",
               "issue_date": "2026-10-08"}
    assert match_record(invoice, BY_ID["A-44"]) is None
    assert run_baseline(invoice, RECORDS)["status"] == "REGU"


def test_one_day_date_drift_defeats_partial_rule():
    # B-706: same invoice number, parties and amount, but the date is one day later.
    invoice = {"invoice_number": "WL-0836", "seller": "Westmere Looms Limited",
               "buyer": "Crescent Fabric Mill Limited", "amount": "61920.00", "currency": "HKD",
               "issue_date": "2026-09-15"}
    assert match_record(invoice, BY_ID["A-76"]) is None
    assert run_baseline(invoice, RECORDS)["status"] == "REGU"


def test_ocr_cases_are_invisible_to_the_strict_baseline():
    b713 = {"invoice_number": "M-76I2", "seller": "東橋測量設備有限公司", "buyer": "山城建築有限公司",
            "amount": "56200.00", "currency": "HKD", "issue_date": "2026-09-17"}
    b714 = {"invoice_number": "WL-O837", "seller": "Westmere Looms Limited",
            "buyer": "Crescent Fabric Mill Limited", "amount": "61920.00", "currency": "HKD",
            "issue_date": "2026-09-17"}
    assert run_baseline(b713, RECORDS)["status"] == "REGU"
    assert run_baseline(b714, RECORDS)["status"] == "REGU"


def test_shared_buyer_alone_is_not_a_match():
    # B-703: buyer/date/amount collide with A-46 but the seller and invoice differ.
    invoice = {"invoice_number": "CB-2509", "seller": "Cedar Bay Furniture Limited",
               "buyer": "Coastal Water Supply Limited", "amount": "86400.00", "currency": "HKD",
               "issue_date": "2026-10-20"}
    # A-46 is the only record with that buyer/date/amount; PART requires invoice + one party
    # or both parties, so the differing seller must block it.
    assert match_record(invoice, BY_ID["A-46"]) is None


def test_swift_receipts_are_deterministic():
    invoice = {"invoice_number": "SP-1158", "seller": "青嶺泵業有限公司", "buyer": "海岸供水有限公司",
               "amount": "29400.00", "currency": "HKD", "issue_date": "2026-10-12"}
    first = run_baseline(invoice, RECORDS, now=FIXED_NOW)["swift"]
    second = run_baseline(dict(invoice), RECORDS, now=FIXED_NOW)["swift"]
    assert first == second
    assert first["status"]["body"]["financing_validation_data_set_details"][0]["financing_request_status"] == "DFIN"
    assert first["document_matches"][0]["body"]["match_type"] == "EXCT"


# ---------------------------------------------------------------------------
# REDU and the official DuplicateDocumentResult shape
# ---------------------------------------------------------------------------

def registered_only(app_id: str, inv: dict) -> TradeRecord:
    return TradeRecord(
        record_id=app_id,
        source_bank="Bank B",
        financing_status="REGISTERED_ONLY",
        invoice_number=inv["invoice_number"],
        seller=inv["seller"],
        buyer=inv["buyer"],
        amount=Decimal(inv["amount"]),
        currency=inv["currency"],
        issue_date=date.fromisoformat(inv["issue_date"]),
        norm_invoice_number=norm(inv["invoice_number"]),
        norm_seller=norm(inv["seller"]),
        norm_buyer=norm(inv["buyer"]),
        sha256_fingerprint=fingerprint(inv),
        registered_by_application=app_id,
    )


B708 = {"invoice_number": "BG-4106", "seller": "Birch Hill Laboratory Glass Limited",
        "buyer": "Juniper Diagnostics Limited", "amount": "18375.00", "currency": "HKD",
        "issue_date": "2026-10-29"}


def test_exact_hit_on_registered_only_record_is_redu():
    records = RECORDS + [registered_only("B-708", B708)]
    result = run_baseline(dict(B708), records, now=FIXED_NOW)
    assert result["status"] == "REDU"
    assert result["status_label"] == "Exact duplicate registered"
    assert result["exact_ids"] == ["B-708"]
    body = result["swift"]["status"]["body"]
    assert body["financing_validation_data_set_details"][0]["financing_request_status"] == "REDU"


def test_exact_hit_on_financed_record_still_wins_over_registered_only():
    sp1158 = {"invoice_number": "SP-1158", "seller": "青嶺泵業有限公司", "buyer": "海岸供水有限公司",
              "amount": "29400.00", "currency": "HKD", "issue_date": "2026-10-12"}
    records = RECORDS + [registered_only("B-701", sp1158)]
    assert run_baseline(dict(sp1158), records, now=FIXED_NOW)["status"] == "DFIN"


def test_document_match_uses_matching_report_and_hides_counterparty_invoice():
    # B-710 partially matches A-87: Ltd vs Limited on the seller only.
    invoice = {"invoice_number": "LTX-2640", "seller": "Tideway Textiles Ltd",
               "buyer": "Island Linen Limited", "amount": "76200.00", "currency": "HKD",
               "issue_date": "2026-10-19"}
    result = run_baseline(invoice, RECORDS, now=FIXED_NOW)
    assert result["status"] == "PDNG"
    matches = result["swift"]["document_matches"]
    assert len(matches) == 1
    body = matches[0]["body"]
    assert "registered_invoice" not in body
    assert "registered_record" not in body
    assert body["match_type"] == "PART"
    report = {row["element_name"]: row["matching_status"] for row in body["matching_report"]}
    assert report == {
        "invoice_number": "MACH",
        "seller": "NMAT",
        "buyer": "MACH",
        "amount": "MACH",
        "currency": "MACH",
        "issue_date": "MACH",
    }
    assert "Tideway Textiles Limited" not in json.dumps(body, ensure_ascii=False)


def test_status_receipt_carries_official_top_level_fields():
    result = run_baseline(dict(B708), RECORDS, now=FIXED_NOW)
    body = result["swift"]["status"]["body"]
    assert body["submitting_financial_institution_identification"] == "BANKBHKHXXX"
    assert body["creation_date_time"] == "2026-12-05T04:30:00.000Z"
    assert body["financing_validation_data_set_details"][0]["errors"] == []


# ---------------------------------------------------------------------------
# Machine validation against the official OpenAPI 1.0.0 document
# ---------------------------------------------------------------------------

SPEC_PATH = Path(__file__).resolve().parents[2] / "SWIFT " / "SWIFT-API-trade-financing-validation-1.0.0.json"


@pytest.fixture(scope="module")
def spec() -> dict:
    assert SPEC_PATH.exists(), f"official spec missing at {SPEC_PATH}"
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))


def validate(spec: dict, schema_name: str, instance) -> None:
    """Validate against #/components/schemas/<name> with all $refs resolved in-document."""
    root = {"$ref": f"#/components/schemas/{schema_name}", "components": spec["components"]}
    validator = Draft7Validator(root, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    assert not errors, "\n".join(f"{list(e.absolute_path)}: {e.message}" for e in errors[:10])


def test_spec_is_the_official_tfv_1_0_0_document(spec):
    assert spec["info"]["title"] == "TradeFinancingValidation"
    assert spec["info"]["version"] == "1.0.0"
    assert "/document-matches/{match-identification}" in spec["paths"]


@pytest.mark.parametrize(
    "invoice, extra_records",
    [
        ({"invoice_number": "SP-1158", "seller": "青嶺泵業有限公司", "buyer": "海岸供水有限公司",
          "amount": "29400.00", "currency": "HKD", "issue_date": "2026-10-12"}, []),          # DFIN
        (B708, [registered_only("B-708", B708)]),                                               # REDU
        ({"invoice_number": "LTX-2640", "seller": "Tideway Textiles Ltd", "buyer": "Island Linen Limited",
          "amount": "76200.00", "currency": "HKD", "issue_date": "2026-10-19"}, []),           # PDNG
        ({"invoice_number": "INV LV-1708 / PO PF-552", "seller": "Lighthouse Valve Co Ltd",
          "buyer": "Pine Ferry Services Limited", "amount": "73450.00", "currency": "HKD",
          "issue_date": "2026-10-16"}, []),                                                     # REGU
    ],
    ids=["DFIN", "REDU", "PDNG", "REGU"],
)
def test_receipts_validate_against_official_schemas(spec, invoice, extra_records):
    swift = run_baseline(dict(invoice), RECORDS + extra_records)["swift"]

    validate(spec, "DataSetRegistration1DataSetsID", swift["post"]["body"])
    assert swift["post"]["http"] == 201

    status_body = swift["status"]["body"]
    validate(spec, "DataSetStatus1", status_body)
    dataset = status_body["financing_validation_data_set_details"][0]
    validate(spec, "RegisteredDataSet1", dataset)
    validate(spec, "InvoiceSummary", dataset["referred_documents"][0]["document_summary"])
    assert dataset["financing_request_status"] in spec["components"]["schemas"]["TradeFinancingStatusCode"]["enum"]
    assert dataset["data_set_validation_service"] in spec["components"]["schemas"]["ValidationService1Code"]["enum"]

    for match in swift["document_matches"]:
        validate(spec, "DuplicateDocumentResult", match["body"])
        assert match["body"]["match_type"] in spec["components"]["schemas"]["MatchTypeCode"]["enum"]
        assert len(match["body"]["matching_report"]) == 6
        for row in match["body"]["matching_report"]:
            validate(spec, "ComparisonResult3", row)
            assert row["matching_status"] in spec["components"]["schemas"]["TradeUtilityMatchingStatus1Code"]["enum"]


def test_identifiers_and_timestamps_match_official_patterns(spec):
    schemas = spec["components"]["schemas"]
    swift = run_baseline(dict(B708), RECORDS + [registered_only("B-708", B708)])["swift"]
    body = swift["status"]["body"]

    bic = re.compile(schemas["AnyBICDec2014Identifier"]["pattern"])
    iso_dt = re.compile(schemas["ISODateTime"]["pattern"])
    uuid4 = re.compile(schemas["UUIDv4Identifier"]["pattern"])

    assert bic.fullmatch(body["submitting_financial_institution_identification"])
    assert iso_dt.fullmatch(body["creation_date_time"])
    assert uuid4.fullmatch(swift["post"]["body"]["request_identification"])
    assert uuid4.fullmatch(body["financing_validation_data_set_details"][0]["data_set_identification"])
    doc = body["financing_validation_data_set_details"][0]["referred_documents"][0]
    assert uuid4.fullmatch(doc["registered_document_identification"])
    for mid in doc["document_duplicate_matches"]["exact_matches"] + doc["document_duplicate_matches"]["partial_matches"]:
        assert uuid4.fullmatch(mid)
    for match in swift["document_matches"]:
        assert uuid4.fullmatch(match["body"]["match_identification"])
        assert iso_dt.fullmatch(match["body"]["matched_date_time"])


def test_every_seeded_record_fits_official_field_lengths(spec):
    max35 = spec["components"]["schemas"]["Max35Text"]["maxLength"]
    max70 = spec["components"]["schemas"]["Max70Text"]["maxLength"]
    for row in HISTORY:
        inv = row["invoice"]
        assert len(inv["invoice_number"]) <= max35
        assert len(inv["seller"]) <= max70 and len(inv["buyer"]) <= max70
