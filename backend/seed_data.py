"""Seed fixture inherited from FTEC5510_Offline_Demo.html, plus two OCR cases.

Bank A records (already financed), Bank B applications B-701..B-712,
and B-713/B-714 which model pure-OCR confusions (0->O, 1->I) combined
with a one-day date drift so the strict baseline cannot match them.
"""

SYSTEM_PROMPT = (
    "Identify prior registrations that may relate to the same receivable as the current invoice. "
    "Compare the roles of the parties, the meaning of document references, and both supporting and "
    "conflicting evidence. A shared buyer or amount alone is insufficient. Return JSON with a "
    "candidates array. For each candidate include its id, reason and evidence, quoting the original "
    "field, current and registered values. Return an empty array if evidence is insufficient. "
    "Optionally identify one confusable record under contrast, with an id and reason. Preserve the "
    "source values."
)

HISTORY = [
    {"record_id": "A-87", "invoice": {"invoice_number": "LTX-2640", "seller": "Tideway Textiles Limited", "buyer": "Island Linen Limited", "amount": "76200.00", "currency": "HKD", "issue_date": "2026-10-19"}, "receivable": "AR-405617", "delivery": "DN-227955", "outstanding": "76200.00"},
    {"record_id": "A-44", "invoice": {"invoice_number": "INV-5472", "seller": "東橋測量設備有限公司", "buyer": "海岸供水有限公司", "amount": "86400.00", "currency": "HKD", "issue_date": "2026-10-08"}, "receivable": "AR-163185", "delivery": "DN-421225", "outstanding": "86400.00"},
    {"record_id": "A-25", "invoice": {"invoice_number": "INV-5472", "seller": "北岸包裝有限公司", "buyer": "東城酒店用品有限公司", "amount": "86400.00", "currency": "HKD", "issue_date": "2026-10-08"}, "receivable": "AR-914030", "delivery": "DN-286108", "outstanding": "86400.00"},
    {"record_id": "A-54", "invoice": {"invoice_number": "M-7612", "seller": "東橋測量設備有限公司", "buyer": "山城建築有限公司", "amount": "56200.00", "currency": "HKD", "issue_date": "2026-09-18"}, "receivable": "AR-492426", "delivery": "DN-655264", "outstanding": "56200.00"},
    {"record_id": "A-84", "invoice": {"invoice_number": "SP-1158", "seller": "青嶺泵業有限公司", "buyer": "海岸供水有限公司", "amount": "29400.00", "currency": "HKD", "issue_date": "2026-10-12"}, "receivable": "AR-163577", "delivery": "DN-739368", "outstanding": "29400.00"},
    {"record_id": "A-46", "invoice": {"invoice_number": "EL-2481", "seller": "North Point Electrical Limited", "buyer": "Coastal Water Supply Limited", "amount": "86400.00", "currency": "HKD", "issue_date": "2026-10-20"}, "receivable": "AR-308884", "delivery": "DN-893902", "outstanding": "86400.00"},
    {"record_id": "A-38", "invoice": {"invoice_number": "SB-2317", "seller": "Vale Logistics Limited", "buyer": "Meridian Cold Stores Limited", "amount": "52800.00", "currency": "HKD", "issue_date": "2026-10-23"}, "receivable": "AR-780263", "delivery": "DN-284193", "outstanding": "52800.00"},
    {"record_id": "A-61", "invoice": {"invoice_number": "LV-1708", "seller": "Lighthouse Valve Company Limited", "buyer": "Pine Ferry Services Limited", "amount": "73450.00", "currency": "HKD", "issue_date": "2026-10-16"}, "receivable": "AR-642081", "delivery": "DN-593066", "outstanding": "73450.00"},
    {"record_id": "A-33", "invoice": {"invoice_number": "WL-0837", "seller": "Westmere Looms Limited", "buyer": "Crescent Fabric Mill Limited", "amount": "61920.00", "currency": "HKD", "issue_date": "2026-09-16"}, "receivable": "AR-407251", "delivery": "DN-215874", "outstanding": "61920.00"},
    {"record_id": "A-63", "invoice": {"invoice_number": "SB-2317", "seller": "Seabrook Bearings Limited", "buyer": "Meridian Cold Stores Limited", "amount": "52800.00", "currency": "HKD", "issue_date": "2026-10-23"}, "receivable": "AR-513802", "delivery": "DN-839014", "outstanding": "52800.00"},
    {"record_id": "A-92", "invoice": {"invoice_number": "PF-552", "seller": "Beacon Ropeworks Limited", "buyer": "Pine Ferry Services Limited", "amount": "73450.00", "currency": "HKD", "issue_date": "2026-10-16"}, "receivable": "AR-970138", "delivery": "DN-476953", "outstanding": "73450.00"},
    {"record_id": "A-76", "invoice": {"invoice_number": "WL-0836", "seller": "Westmere Looms Limited", "buyer": "Crescent Fabric Mill Limited", "amount": "61920.00", "currency": "HKD", "issue_date": "2026-09-14"}, "receivable": "AR-826039", "delivery": "DN-306718", "outstanding": "61920.00"},
]

APPLICATIONS = [
    {"app_id": "B-701", "invoice": {"invoice_number": "SP-1158", "seller": "青嶺泵業有限公司", "buyer": "海岸供水有限公司", "amount": "29400.00", "currency": "HKD", "issue_date": "2026-10-12"}, "receivable": "AR-163577", "delivery": "DN-739368"},
    {"app_id": "B-702", "invoice": {"invoice_number": "INV-5472", "seller": "East Bridge Survey Equipment Limited", "buyer": "Coastal Water Supply Limited", "amount": "86400.00", "currency": "HKD", "issue_date": "2026-10-08"}, "receivable": "AR-163185", "delivery": "DN-421225"},
    {"app_id": "B-703", "invoice": {"invoice_number": "CB-2509", "seller": "Cedar Bay Furniture Limited", "buyer": "Coastal Water Supply Limited", "amount": "86400.00", "currency": "HKD", "issue_date": "2026-10-20"}, "receivable": "AR-658930", "delivery": "DN-672547"},
    {"app_id": "B-704", "invoice": {"invoice_number": "SB-2317", "seller": "Seabrook Bearings Ltd (Kowloon Works)", "buyer": "Meridian Cold Stores Ltd c/o Vale Logistics", "amount": "52800.00", "currency": "HKD", "issue_date": "2026-10-23"}, "receivable": "AR-513802", "delivery": "DN-839014"},
    {"app_id": "B-705", "invoice": {"invoice_number": "INV LV-1708 / PO PF-552", "seller": "Lighthouse Valve Co Ltd", "buyer": "Pine Ferry Services Limited", "amount": "73450.00", "currency": "HKD", "issue_date": "2026-10-16"}, "receivable": "AR-642081", "delivery": "DN-593066"},
    {"app_id": "B-706", "invoice": {"invoice_number": "WL-0836", "seller": "Westmere Looms Limited", "buyer": "Crescent Fabric Mill Limited", "amount": "61920.00", "currency": "HKD", "issue_date": "2026-09-15"}, "receivable": "AR-826039", "delivery": "DN-306718"},
    {"app_id": "B-707", "invoice": {"invoice_number": "WL-0924", "seller": "Westmere Looms Limited", "buyer": "Crescent Fabric Mill Limited", "amount": "61920.00", "currency": "HKD", "issue_date": "2026-10-15"}, "receivable": "AR-318635", "delivery": "DN-628476"},
    {"app_id": "B-708", "invoice": {"invoice_number": "BG-4106", "seller": "Birch Hill Laboratory Glass Limited", "buyer": "Juniper Diagnostics Limited", "amount": "18375.00", "currency": "HKD", "issue_date": "2026-10-29"}, "receivable": "AR-671309", "delivery": "DN-590462"},
    {"app_id": "B-709", "invoice": {"invoice_number": "PF-552", "seller": "Elm Quay Instruments Limited", "buyer": "Bayview Calibration Limited", "amount": "73450.00", "currency": "HKD", "issue_date": "2026-10-16"}, "receivable": "AR-162087", "delivery": "DN-420381"},
    {"app_id": "B-710", "invoice": {"invoice_number": "LTX-2640", "seller": "Tideway Textiles Ltd", "buyer": "Island Linen Limited", "amount": "76200.00", "currency": "HKD", "issue_date": "2026-10-19"}, "receivable": "AR-405617", "delivery": "DN-227955"},
    {"app_id": "B-711", "invoice": {"invoice_number": "SB-2352", "seller": "Seabrook Bearings Limited", "buyer": "Vale Logistics Limited", "amount": "52800.00", "currency": "HKD", "issue_date": "2026-10-26"}, "receivable": "AR-219864", "delivery": "DN-641902"},
    {"app_id": "B-712", "invoice": {"invoice_number": "BG-4106", "seller": "Birch Hill Laboratory Glass Ltd", "buyer": "Juniper Diagnostics Limited", "amount": "18375.00", "currency": "HKD", "issue_date": "2026-10-29"}, "receivable": "AR-671309", "delivery": "DN-590462"},
    # OCR-only cases: digit 1 misread as I, digit 0 misread as O, each with a one-day date drift.
    {"app_id": "B-713", "invoice": {"invoice_number": "M-76I2", "seller": "東橋測量設備有限公司", "buyer": "山城建築有限公司", "amount": "56200.00", "currency": "HKD", "issue_date": "2026-09-17"}, "receivable": "AR-492426", "delivery": "DN-655264"},
    {"app_id": "B-714", "invoice": {"invoice_number": "WL-O837", "seller": "Westmere Looms Limited", "buyer": "Crescent Fabric Mill Limited", "amount": "61920.00", "currency": "HKD", "issue_date": "2026-09-17"}, "receivable": "AR-407251", "delivery": "DN-215874"},
]
