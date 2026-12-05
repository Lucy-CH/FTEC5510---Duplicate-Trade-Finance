"""Read-only SQL tool set exposed to the LLM.

Every query runs:
  * through a validator that only permits a single SELECT over trade_records, LIMIT <= 20;
  * on the dedicated read-only role (or the main role inside SET TRANSACTION READ ONLY);
  * with a full execution trace (SQL, parameters, row count, rows) recorded for audit.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import text

from db import get_readonly_engine

MAX_LIMIT = 20
_MAX_SQL_LENGTH = 2000

FORBIDDEN_KEYWORDS = {
    "insert", "update", "delete", "drop", "alter", "create", "truncate", "grant", "revoke",
    "copy", "call", "do", "vacuum", "analyze", "merge", "comment", "set", "reset", "lock",
    "notify", "listen", "execute", "prepare", "deallocate", "begin", "commit", "rollback",
    "savepoint", "into", "pg_sleep", "pg_read_file", "pg_ls_dir", "dblink", "set_config",
    "current_setting", "pg_terminate_backend", "pg_cancel_backend", "lo_import", "lo_export",
}
FORBIDDEN_TABLES = {
    "ground_truth_ledger", "applications", "review_flags", "information_schema", "pg_catalog",
    "pg_class", "pg_user", "pg_authid", "pg_shadow", "pg_stat_activity", "pg_stat_user_tables",
    "pg_tables", "pg_views", "pg_proc", "pg_namespace", "pg_database", "pg_settings",
}
ALLOWED_TABLE = "trade_records"
ALLOWED_KEYWORD_FIELDS = {"invoice_number", "seller", "buyer"}
RECORD_COLUMNS = (
    "record_id, invoice_number, seller, buyer, amount, currency, issue_date, "
    "source_bank, financing_status"
)


class SqlToolError(ValueError):
    pass


def validate_readonly_sql(sql: str) -> str:
    """Validate and normalize a read-only query. Returns SQL with LIMIT enforced (<= 20)."""
    if not isinstance(sql, str) or not sql.strip():
        raise SqlToolError("SQL must be a non-empty string.")
    raw = sql.strip()
    if len(raw) > _MAX_SQL_LENGTH:
        raise SqlToolError(f"SQL is longer than {_MAX_SQL_LENGTH} characters.")
    if "--" in raw or "/*" in raw or "*/" in raw:
        raise SqlToolError("SQL comments are not permitted.")

    statement = raw[:-1] if raw.endswith(";") else raw
    if ";" in statement:
        raise SqlToolError("Only a single statement is permitted.")

    lowered = statement.lower()
    if not re.match(r"^\s*(select|with)\b", lowered):
        raise SqlToolError("Only SELECT statements are permitted.")

    for word in FORBIDDEN_KEYWORDS:
        if re.search(rf"(?<![a-z_]){word}(?![a-z_])", lowered):
            raise SqlToolError(f"Forbidden keyword detected: {word.upper()}.")

    for table in FORBIDDEN_TABLES:
        if re.search(rf"(?<![a-z_]){table}(?![a-z_])", lowered):
            raise SqlToolError(f"Access to {table} is not permitted.")

    referenced = re.findall(r"\b(?:from|join)\s+([a-zA-Z_][\w.]*)", lowered)
    if not referenced:
        raise SqlToolError("A FROM clause over trade_records is required.")
    for ref in referenced:
        if ref.split(".")[-1] != ALLOWED_TABLE:
            raise SqlToolError(f"Only the {ALLOWED_TABLE} table may be queried (found {ref}).")
    if ALLOWED_TABLE not in lowered:
        raise SqlToolError(f"Only the {ALLOWED_TABLE} table may be queried.")

    limit_match = re.search(r"\blimit\s+(\d+)", lowered)
    if limit_match:
        limit = int(limit_match.group(1))
        if limit > MAX_LIMIT:
            statement = re.sub(r"\blimit\s+\d+", f"LIMIT {MAX_LIMIT}", statement, flags=re.IGNORECASE)
        elif limit < 1:
            raise SqlToolError("LIMIT must be at least 1.")
    else:
        offset = re.search(r"\boffset\b", lowered)
        if offset:
            statement = statement[: offset.start()] + f"LIMIT {MAX_LIMIT} " + statement[offset.start():]
        else:
            statement = statement + f" LIMIT {MAX_LIMIT}"
    return statement


def _jsonable(value):
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


class ToolSession:
    """Executes tool calls and records the full trace for review_flags.tool_calls."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    # --- internal execution -------------------------------------------------
    def _execute(self, tool: str, arguments: dict, sql: str, params: dict) -> dict:
        started = time.perf_counter()
        entry = {
            "step": len(self.calls) + 1,
            "tool": tool,
            "arguments": arguments,
            "sql": sql,
            "params": {k: _jsonable(v) for k, v in params.items()},
            "row_count": 0,
            "rows": [],
            "duration_ms": 0,
            "error": None,
        }
        try:
            engine = get_readonly_engine()
            with engine.connect() as conn:
                if engine.dialect.name == "postgresql":
                    conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                    conn.exec_driver_sql("SET LOCAL statement_timeout = '5000ms'")
                result = conn.execute(text(sql), params)
                rows = [{k: _jsonable(v) for k, v in row._mapping.items()} for row in result.fetchall()]
                conn.rollback()
            entry["row_count"] = len(rows)
            entry["rows"] = rows[:MAX_LIMIT]
            return {"rows": entry["rows"], "row_count": entry["row_count"], "sql": sql}
        except Exception as exc:  # noqa: BLE001 - surfaced to the model and the audit log
            entry["error"] = str(exc)
            return {"error": str(exc), "rows": [], "row_count": 0, "sql": sql}
        finally:
            entry["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
            self.calls.append(entry)

    # --- tools --------------------------------------------------------------
    def query_records_by_amount_date(
        self, amount, currency: str, date_from: str, date_to: str, date_pad_days: int = 1
    ) -> dict:
        try:
            amt = Decimal(str(amount))
        except Exception as exc:  # noqa: BLE001
            raise SqlToolError(f"Invalid amount: {amount!r}") from exc
        try:
            start = date.fromisoformat(str(date_from)) - timedelta(days=max(0, min(int(date_pad_days), 3)))
            end = date.fromisoformat(str(date_to)) + timedelta(days=max(0, min(int(date_pad_days), 3)))
        except ValueError as exc:
            raise SqlToolError("date_from/date_to must be ISO dates (YYYY-MM-DD).") from exc
        currency = str(currency).upper().strip()[:3]
        sql = (
            f"SELECT {RECORD_COLUMNS} FROM trade_records "
            "WHERE amount = :amount AND UPPER(currency) = :currency "
            "AND issue_date BETWEEN :date_from AND :date_to "
            "ORDER BY issue_date, record_id LIMIT 20"
        )
        params = {"amount": amt, "currency": currency, "date_from": start, "date_to": end}
        return self._execute(
            "query_records_by_amount_date",
            {"amount": str(amount), "currency": currency, "date_from": date_from, "date_to": date_to,
             "date_pad_days": date_pad_days},
            sql,
            params,
        )

    def search_records_by_keyword(self, keyword: str, field: str = "invoice_number") -> dict:
        if field not in ALLOWED_KEYWORD_FIELDS:
            raise SqlToolError(f"field must be one of {sorted(ALLOWED_KEYWORD_FIELDS)}")
        keyword = str(keyword).strip()
        if not keyword:
            raise SqlToolError("keyword must not be empty.")
        sql = (
            f"SELECT {RECORD_COLUMNS} FROM trade_records "
            f"WHERE {field} ILIKE :keyword ORDER BY issue_date DESC, record_id LIMIT 20"
        )
        return self._execute(
            "search_records_by_keyword", {"keyword": keyword, "field": field}, sql,
            {"keyword": f"%{keyword}%"},
        )

    def get_record_details(self, record_id: str) -> dict:
        sql = (
            f"SELECT {RECORD_COLUMNS}, norm_invoice_number, norm_seller, norm_buyer, sha256_fingerprint "
            "FROM trade_records WHERE record_id = :record_id LIMIT 5"
        )
        return self._execute("get_record_details", {"record_id": record_id}, sql, {"record_id": str(record_id)})

    def run_readonly_sql(self, sql: str) -> dict:
        safe_sql = validate_readonly_sql(sql)
        return self._execute("run_readonly_sql", {"sql": sql}, safe_sql, {})


TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "query_records_by_amount_date",
            "description": (
                "Find registered invoices with the exact amount and currency whose issue date falls in the "
                "given window. The window is padded by +/-1 day by default to catch one-day OCR/date drift. "
                "Use this first for every screening."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "amount": {"type": "string", "description": "Decimal amount, e.g. '86400.00'."},
                    "currency": {"type": "string", "description": "ISO currency, e.g. 'HKD'."},
                    "date_from": {"type": "string", "description": "Start of window, YYYY-MM-DD."},
                    "date_to": {"type": "string", "description": "End of window, YYYY-MM-DD."},
                    "date_pad_days": {"type": "integer", "description": "Extra days on each side, 0-3. Default 1."},
                },
                "required": ["amount", "currency", "date_from", "date_to"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_records_by_keyword",
            "description": (
                "Case-insensitive substring search on one field: invoice_number, seller or buyer. "
                "Useful for OCR variants, 'Ltd'/'Limited', 'INV'/'PO' prefixes, Chinese/English names "
                "and c/o arrangements. Search by party name when the invoice number may be misread."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string"},
                    "field": {"type": "string", "enum": ["invoice_number", "seller", "buyer"]},
                },
                "required": ["keyword", "field"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_record_details",
            "description": "Fetch every stored field and financing status for one record_id.",
            "parameters": {
                "type": "object",
                "properties": {"record_id": {"type": "string"}},
                "required": ["record_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_readonly_sql",
            "description": (
                "Run a single read-only SELECT over trade_records only (LIMIT is capped at 20). "
                "Any other table or any write statement is rejected."
            ),
            "parameters": {
                "type": "object",
                "properties": {"sql": {"type": "string"}},
                "required": ["sql"],
            },
        },
    },
]
