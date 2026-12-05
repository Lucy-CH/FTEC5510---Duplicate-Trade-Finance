"""Mocked unit tests for the DeepSeek-compatible tool-calling loop."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from core import llm_agent
from models import TradeRecord

INVOICE = {
    "invoice_number": "SB-2317",
    "seller": "Seabrook Bearings Ltd (Kowloon Works)",
    "buyer": "Meridian Cold Stores Ltd c/o Vale Logistics",
    "amount": "52800.00",
    "currency": "HKD",
    "issue_date": "2026-10-23",
}

RECORD = TradeRecord(
    record_id="A-63",
    source_bank="Bank A",
    financing_status="FINANCED",
    invoice_number="SB-2317",
    seller="Seabrook Bearings Limited",
    buyer="Meridian Cold Stores Limited",
    amount=Decimal("52800.00"),
    currency="HKD",
    issue_date=date(2026, 10, 23),
)


def valid_payload() -> str:
    return json.dumps(
        {
            "candidates": [
                {
                    "id": "A-63",
                    "reason": "Same invoice number, amount and date; c/o marks the receiving role.",
                    "evidence": [
                        {"field": "invoice_number", "current": "SB-2317", "registered": "SB-2317"}
                    ],
                }
            ],
            "contrast": None,
        }
    )


def invalid_payload() -> str:
    return json.dumps(
        {
            "candidates": [
                {
                    "id": "A-999",
                    "reason": "Invented record.",
                    "evidence": [
                        {"field": "invoice_number", "current": "SB-2317", "registered": "SB-2317"}
                    ],
                }
            ]
        }
    )


def message(content=None, tool_calls=None, reasoning_content=None):
    return SimpleNamespace(content=content, tool_calls=tool_calls, reasoning_content=reasoning_content)


def response(msg, prompt=10, completion=5):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=msg)],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion),
    )


class FakeCompletions:
    def __init__(self, responses, captures):
        self.responses = list(responses)
        self.captures = captures

    def create(self, **kwargs):
        self.captures.append(kwargs)
        return self.responses.pop(0)


class FakeClient:
    def __init__(self, responses):
        self.captures = []
        self.chat = SimpleNamespace(completions=FakeCompletions(responses, self.captures))


class FakeToolSession:
    def __init__(self):
        self.calls = []

    def query_records_by_amount_date(self, **arguments):
        self.calls.append(
            {
                "step": len(self.calls) + 1,
                "tool": "query_records_by_amount_date",
                "arguments": arguments,
                "sql": "SELECT record_id FROM trade_records LIMIT 20",
                "params": {},
                "row_count": 1,
                "rows": [{"record_id": "A-63"}],
                "duration_ms": 1.0,
                "error": None,
            }
        )
        return {"rows": [{"record_id": "A-63"}], "row_count": 1, "sql": "SELECT record_id FROM trade_records LIMIT 20"}


def fake_settings(**overrides):
    values = {
        "llm_model": "deepseek-flash",
        "llm_temperature": 0.0,
        "llm_thinking": False,
        "llm_reasoning_effort": "",
        "llm_max_tool_rounds": 5,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def install(monkeypatch, responses, **settings_overrides):
    client = FakeClient(responses)
    monkeypatch.setattr(llm_agent, "_client", lambda: client)
    monkeypatch.setattr(llm_agent, "ToolSession", FakeToolSession)
    monkeypatch.setattr(llm_agent, "_records_by_id", lambda: {"A-63": RECORD})
    monkeypatch.setattr(llm_agent, "settings", fake_settings(**settings_overrides))
    return client


TOOL_CALL = SimpleNamespace(
    id="call-1",
    function=SimpleNamespace(
        name="query_records_by_amount_date",
        arguments=json.dumps(
            {
                "amount": "52800.00",
                "currency": "HKD",
                "date_from": "2026-10-23",
                "date_to": "2026-10-23",
            }
        ),
    ),
)


def test_thinking_mode_echoes_reasoning_content_in_multiturn_tool_loop(monkeypatch):
    client = install(
        monkeypatch,
        [
            response(message(content=None, tool_calls=[TOOL_CALL], reasoning_content="Query the registry first.")),
            response(message(content=valid_payload(), reasoning_content=None)),
        ],
        llm_thinking=True,
        llm_reasoning_effort="high",
    )

    result = llm_agent.screen_with_llm(INVOICE)

    assert result["status"] == "ok"
    assert result["candidates"][0]["id"] == "A-63"
    # Thinking mode: vendor extension, no sampling parameters.
    assert "temperature" not in client.captures[0]
    assert client.captures[0]["extra_body"] == {
        "thinking": {"type": "enabled"},
        "reasoning_effort": "high",
    }
    # The second request must replay the assistant turn with reasoning_content verbatim.
    assistant = next(m for m in client.captures[1]["messages"] if m.get("role") == "assistant")
    assert assistant["reasoning_content"] == "Query the registry first."
    assert assistant["content"] == ""
    assert assistant["tool_calls"][0]["id"] == "call-1"
    assert result["reasoning_trace"] == ["Query the registry first."]
    assert result["usage"] == {"prompt_tokens": 20, "completion_tokens": 10}


def test_non_thinking_mode_sends_temperature_without_thinking_extension(monkeypatch):
    client = install(
        monkeypatch,
        [response(message(content=json.dumps({"candidates": [], "contrast": None})))],
        llm_thinking=False,
    )

    result = llm_agent.screen_with_llm(INVOICE)

    assert result["status"] == "ok"
    assert result["candidates"] == []
    assert client.captures[0]["temperature"] == 0.0
    assert "extra_body" not in client.captures[0]
    assert client.captures[0]["tools"]
    # A single-turn answer has no assistant message to replay.
    assert all(m.get("role") != "assistant" for m in client.captures[0]["messages"])


def test_retry_records_first_errors_and_accumulates_usage(monkeypatch):
    client = install(
        monkeypatch,
        [
            response(message(content=invalid_payload()), prompt=11, completion=3),
            response(message(content=valid_payload()), prompt=13, completion=7),
        ],
        llm_thinking=False,
    )

    result = llm_agent.screen_with_llm(INVOICE)

    assert result["status"] == "ok"
    assert len(client.captures) == 2
    verification = result["verification"]
    assert verification["retried"] is True
    assert verification["first_errors"]
    assert any("A-999" in error for error in verification["first_errors"])
    assert result["usage"] == {"prompt_tokens": 24, "completion_tokens": 10}
    retry_messages = client.captures[1]["messages"]
    assert "failed deterministic verification" in retry_messages[-1]["content"]


def test_thinking_without_reasoning_effort_omits_the_key(monkeypatch):
    client = install(
        monkeypatch,
        [response(message(content=json.dumps({"candidates": [], "contrast": None})))],
        llm_thinking=True,
        llm_reasoning_effort="",
    )

    llm_agent.screen_with_llm(INVOICE)

    assert client.captures[0]["extra_body"] == {"thinking": {"type": "enabled"}}
    assert "temperature" not in client.captures[0]
