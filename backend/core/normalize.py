from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

FIELD_ORDER = ["invoice_number", "seller", "buyer", "amount", "currency", "issue_date"]


def norm(value) -> str:
    """NFKC + lower + trim + collapse whitespace (matches the prototype's norm())."""
    text = unicodedata.normalize("NFKC", str(value if value is not None else ""))
    return " ".join(text.strip().lower().split())


def amount_str(value) -> str:
    try:
        return f"{Decimal(str(value)):.2f}"
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid amount: {value!r}") from exc


def amount_equal(a, b) -> bool:
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except (InvalidOperation, ValueError):
        return False


def iso_date(value) -> str:
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def canonical_values(invoice: dict) -> list[str]:
    return [
        str(invoice["invoice_number"]),
        str(invoice["seller"]),
        str(invoice["buyer"]),
        amount_str(invoice["amount"]),
        str(invoice["currency"]).upper(),
        iso_date(invoice["issue_date"]),
    ]


def fingerprint(invoice: dict) -> str:
    payload = json.dumps(canonical_values(invoice), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def identifier(hexdigest: str) -> str:
    """Deterministic UUID-shaped identifier, same construction as the prototype."""
    h = hexdigest[:12] + "4" + hexdigest[13:16] + format((int(hexdigest[16], 16) & 3) | 8, "x") + hexdigest[17:32]
    return "-".join([h[:8], h[8:12], h[12:16], h[16:20], h[20:]])


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
