"""Right track: multi-turn tool-calling LLM screening with deterministic verification."""

from __future__ import annotations

import json
import logging
import re

from openai import OpenAI

from config import settings
from core.verify import verify_llm_output
from core.sql_tools import TOOL_SPECS, SqlToolError, ToolSession
from db import SessionLocal
from models import TradeRecord
from seed_data import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

PROTOCOL = """

SCREENING PROTOCOL
You are the semantic duplicate-financing screener for a trade-finance registry. The registry
(trade_records) contains invoices already financed or registered by other banks. Screen the
current invoice for the SAME RECEIVABLE.

Workflow:
1. Call query_records_by_amount_date with the invoice amount, currency and its issue date as
   both date_from and date_to. The tool pads the window by one day, which is intended.
2. Call search_records_by_keyword for distinctive seller, buyer and invoice-number fragments.
   Party names may be translated (Chinese/English), abbreviated (Ltd / Limited / Co Ltd), or
   contain OCR confusions (0/O, 1/I/l). Invoice fields may mix INV and PO references, or use c/o.
3. Call get_record_details for any close record before deciding.
4. Decide whether each candidate is the same receivable. Same buyer, same amount, same date or
   the same invoice number alone is never sufficient: compare the transaction roles too.

Return ONLY one JSON object, no prose and no code fence:
{"candidates":[{"id":"A-00","reason":"...","evidence":[{"field":"seller","current":"...","registered":"..."}]}],"contrast":{"id":"A-00","reason":"..."} or null}

Hard rules:
- candidates must only contain record_id values returned by the tools.
- evidence.field must be one of invoice_number, seller, buyer, amount, currency, issue_date.
- evidence.current must be copied verbatim from the current invoice.
- evidence.registered must be copied verbatim from the registered record.
- Include at least two evidence rows for every candidate, and always quote the field that
  distinguishes a true duplicate from a look-alike.
- If the evidence is insufficient, return {"candidates":[],"contrast":null}.
"""


def _client() -> OpenAI | None:
    if not settings.llm_configured:
        return None
    return OpenAI(api_key=settings.llm_api_key, base_url=settings.llm_base_url)


def _accumulate_usage(usage: dict, response) -> None:
    if getattr(response, "usage", None):
        usage["prompt_tokens"] += response.usage.prompt_tokens or 0
        usage["completion_tokens"] += response.usage.completion_tokens or 0


def _create_completion(client, messages: list[dict], tool_choice: str):
    """Single call site for every Chat Completions request.

    DeepSeek thinking mode expects the vendor extension in ``extra_body`` and may reject
    sampling parameters, so temperature is only sent when thinking is disabled. The same
    helper keeps OpenAI and Ollama compatible through the plain OpenAI parameter set.
    """
    kwargs: dict = {
        "model": settings.llm_model,
        "messages": messages,
        "tools": TOOL_SPECS,
        "tool_choice": tool_choice,
    }
    if settings.llm_thinking:
        extra_body: dict = {"thinking": {"type": "enabled"}}
        if settings.llm_reasoning_effort:
            extra_body["reasoning_effort"] = settings.llm_reasoning_effort
        kwargs["extra_body"] = extra_body
    else:
        kwargs["temperature"] = settings.llm_temperature
    return client.chat.completions.create(**kwargs)


def _assistant_message(message) -> dict:
    """Rebuild the assistant turn for the next request.

    DeepSeek thinking mode requires reasoning_content to be echoed back verbatim on every
    assistant message that carries tool_calls, otherwise the follow-up request fails with 400.
    """
    payload: dict = {
        "role": "assistant",
        "content": message.content or "",
        "tool_calls": [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments},
            }
            for tc in message.tool_calls
        ],
    }
    reasoning = getattr(message, "reasoning_content", None)
    if reasoning is not None:
        payload["reasoning_content"] = reasoning
    return payload


def _parse_json(content: str | None) -> dict | None:
    if not content:
        return None
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None


def _tool_message_payload(result: dict) -> str:
    return json.dumps(
        {"result": result.get("rows", []), "row_count": result.get("row_count", 0),
         "error": result.get("error"), "executed_sql": result.get("sql")},
        ensure_ascii=False, default=str,
    )


def _records_by_id() -> dict[str, TradeRecord]:
    with SessionLocal() as db:
        return {r.record_id: r for r in db.query(TradeRecord).all()}


def screen_with_llm(invoice: dict) -> dict:
    client = _client()
    if client is None:
        return {
            "status": "unavailable",
            "model": settings.llm_model,
            "candidates": [],
            "contrast": None,
            "rounds": 0,
            "tool_calls": [],
            "verification": {"ok": False, "errors": ["LLM_API_KEY is not configured."]},
            "raw_output": None,
            "errors": ["LLM_API_KEY is not configured. Baseline-only screening was applied."],
        }

    session = ToolSession()
    records_by_id = _records_by_id()
    reasoning_trace: list[str] = []
    last_reasoning = None
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT + PROTOCOL},
        {"role": "user", "content": json.dumps({"current_invoice": invoice}, ensure_ascii=False)},
    ]
    last_content = None
    status = "error"
    errors: list[str] = []
    usage = {"prompt_tokens": 0, "completion_tokens": 0}
    rounds = 0

    try:
        for rounds in range(1, settings.llm_max_tool_rounds + 1):
            response = _create_completion(client, messages, "auto")
            _accumulate_usage(usage, response)
            message = response.choices[0].message
            reasoning = getattr(message, "reasoning_content", None)
            if reasoning:
                reasoning_trace.append(reasoning)
            if message.tool_calls:
                messages.append(_assistant_message(message))
                for tc in message.tool_calls:
                    name = tc.function.name
                    try:
                        arguments = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError as exc:
                        arguments = {}
                        result = {"error": f"Invalid tool arguments: {exc}", "rows": [], "row_count": 0}
                    else:
                        if hasattr(session, name) and name not in {"calls", "_execute", "reject"}:
                            try:
                                result = getattr(session, name)(**arguments)
                            except SqlToolError as exc:
                                result = {"error": str(exc), "rows": [], "row_count": 0, "sql": None}
                                session.calls.append(
                                    {
                                        "step": len(session.calls) + 1,
                                        "tool": name,
                                        "arguments": arguments,
                                        "sql": None,
                                        "params": {},
                                        "row_count": 0,
                                        "rows": [],
                                        "duration_ms": 0,
                                        "error": str(exc),
                                    }
                                )
                            except TypeError as exc:
                                result = {"error": f"Bad arguments: {exc}", "rows": [], "row_count": 0, "sql": None}
                        else:
                            result = {"error": f"Unknown tool: {name}", "rows": [], "row_count": 0, "sql": None}
                    messages.append(
                        {"role": "tool", "tool_call_id": tc.id, "content": _tool_message_payload(result)}
                    )
                continue
            last_content = message.content
            last_reasoning = reasoning
            status = "ok"
            break

        if last_content is None:
            # Tool budget exhausted: force a final JSON answer without tools.
            messages.append(
                {"role": "user", "content": "Tool budget exhausted. Return the final JSON decision now."}
            )
            response = _create_completion(client, messages, "none")
            _accumulate_usage(usage, response)
            final_message = response.choices[0].message
            last_content = final_message.content
            last_reasoning = getattr(final_message, "reasoning_content", None)
            if last_reasoning:
                reasoning_trace.append(last_reasoning)
            status = "ok"

        payload = _parse_json(last_content)
        if payload is None:
            errors.append("Model did not return parseable JSON.")
            verification = {"ok": False, "errors": errors, "candidates": [], "contrast": None}
        else:
            verification = verify_llm_output(payload, invoice, records_by_id)
            if not verification["ok"]:
                # Feedback loop: give the model its own errors and retry exactly once.
                first_errors = list(verification["errors"])
                retry_assistant: dict = {"role": "assistant", "content": last_content or ""}
                if last_reasoning is not None:
                    retry_assistant["reasoning_content"] = last_reasoning
                messages.append(retry_assistant)
                messages.append(
                    {
                        "role": "user",
                        "content": "Your output failed deterministic verification:\n- "
                        + "\n- ".join(verification["errors"])
                        + "\nCorrect it and return ONLY the corrected JSON object.",
                    }
                )
                retry = _create_completion(client, messages, "none")
                _accumulate_usage(usage, retry)
                retry_message = retry.choices[0].message
                retry_reasoning = getattr(retry_message, "reasoning_content", None)
                if retry_reasoning:
                    reasoning_trace.append(retry_reasoning)
                last_content = retry_message.content
                payload = _parse_json(last_content)
                verification = (
                    verify_llm_output(payload, invoice, records_by_id)
                    if payload is not None
                    else {"ok": False, "errors": ["Retry did not return parseable JSON."],
                          "candidates": [], "contrast": None}
                )
                if payload is not None:
                    verification["retried"] = True
                    verification["first_errors"] = first_errors
    except Exception as exc:  # noqa: BLE001 - surface provider errors to the audit log
        logger.exception("LLM screening failed")
        return {
            "status": "error",
            "model": settings.llm_model,
            "candidates": [],
            "contrast": None,
            "rounds": rounds,
            "tool_calls": session.calls,
            "verification": {"ok": False, "errors": [f"LLM error: {exc}"], "candidates": [], "contrast": None},
            "raw_output": last_content,
            "errors": [str(exc)],
            "usage": usage,
            "reasoning_trace": reasoning_trace,
        }

    return {
        "status": status if verification["ok"] else "verification_failed",
        "model": settings.llm_model,
        "candidates": verification.get("candidates", []),
        "contrast": verification.get("contrast"),
        "rounds": rounds,
        "tool_calls": session.calls,
        "verification": verification,
        "raw_output": last_content,
        "errors": verification.get("errors", []),
        "usage": usage,
        "reasoning_trace": reasoning_trace,
    }
