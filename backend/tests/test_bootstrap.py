"""Production bootstrap helpers (used by entrypoint.sh before uvicorn starts)."""

from unittest.mock import MagicMock

import pytest

import bootstrap


def test_readonly_password_statement_quotes_literal_safely():
    stmt = bootstrap.readonly_password_statement("a'b\\c")
    assert stmt.startswith('ALTER ROLE "llm_readonly" WITH PASSWORD')
    # psycopg Literal: single quotes doubled, backslashes escaped under E'' syntax
    assert "E'a''b\\\\c'" in stmt
    assert "a'b\\c'" not in stmt


def test_readonly_password_statement_rejects_empty():
    with pytest.raises(ValueError):
        bootstrap.readonly_password_statement("")


def test_set_readonly_password_skips_when_unset():
    engine = MagicMock()
    assert bootstrap.set_readonly_password(engine, "") is False
    engine.begin.assert_not_called()


def test_set_readonly_password_executes_alter_role():
    engine = MagicMock()
    conn = engine.begin.return_value.__enter__.return_value
    assert bootstrap.set_readonly_password(engine, "s3cret") is True
    executed = conn.execute.call_args[0][0]
    assert 'ALTER ROLE "llm_readonly" WITH PASSWORD' in str(executed)
    assert "'s3cret'" in str(executed)


def test_wait_for_db_times_out(monkeypatch):
    monkeypatch.setattr(bootstrap, "database_ready", lambda: False)
    monkeypatch.setattr(bootstrap.time, "sleep", lambda _s: None)
    with pytest.raises(SystemExit):
        bootstrap.wait_for_db(attempts=3)


def test_wait_for_db_returns_when_ready(monkeypatch):
    calls = iter([False, False, True])
    monkeypatch.setattr(bootstrap, "database_ready", lambda: next(calls))
    monkeypatch.setattr(bootstrap.time, "sleep", lambda _s: None)
    bootstrap.wait_for_db(attempts=5)
