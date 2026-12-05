import pytest

from core.sql_tools import SqlToolError, validate_readonly_sql


def test_accepts_plain_select_and_appends_limit():
    sql = validate_readonly_sql("SELECT record_id FROM trade_records WHERE seller ILIKE '%lt%'")
    assert sql.endswith("LIMIT 20")


def test_clamps_oversized_limit():
    sql = validate_readonly_sql("SELECT * FROM trade_records LIMIT 500")
    assert "LIMIT 20" in sql.upper()
    assert "LIMIT 500" not in sql.upper()


def test_preserves_small_limit():
    assert "LIMIT 5" in validate_readonly_sql("SELECT * FROM trade_records LIMIT 5")


def test_inserts_limit_before_offset():
    sql = validate_readonly_sql("SELECT * FROM trade_records ORDER BY record_id OFFSET 3")
    assert "LIMIT 20 OFFSET 3" in sql


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM trade_records",
        "UPDATE trade_records SET amount = 0",
        "INSERT INTO trade_records (record_id) VALUES ('X')",
        "DROP TABLE trade_records",
        "TRUNCATE trade_records",
        "SELECT * FROM ground_truth_ledger",
        "SELECT * FROM applications",
        "SELECT * FROM review_flags",
        "WITH x AS (DELETE FROM trade_records RETURNING *) SELECT * FROM x",
        "SELECT * FROM trade_records; DELETE FROM trade_records",
        "SELECT * FROM trade_records -- sneaky",
        "SELECT * FROM information_schema.tables",
        "SELECT * FROM trade_records UNION SELECT * FROM ground_truth_ledger",
    ],
)
def test_rejects_writes_and_hidden_tables(sql):
    with pytest.raises(SqlToolError):
        validate_readonly_sql(sql)


def test_rejects_non_select():
    with pytest.raises(SqlToolError):
        validate_readonly_sql("EXPLAIN ANALYZE SELECT * FROM trade_records")
