"""HTTP Accept negotiation, FastAPI/Starlette response helpers, and MCP adapters."""
from __future__ import annotations

import json
from typing import Any, Iterable

from .codec import LeaneRecord, encode


def http_negotiate(accept_header: str | None = None, query_format: str | None = None) -> str:
    q = (query_format or "").strip().lower()
    if q in ("leane", "json"):
        return q
    acc = (accept_header or "").lower()
    if "text/vnd.leane" in acc or "application/leane" in acc:
        return "leane"
    return "json"


def mcp_text_result(records: Iterable[LeaneRecord | dict[str, Any]], **opts: Any) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": encode(records, **opts)}],
        "_meta": {"format": "leane/1.0"},
    }


def openai_tool_result(tool_call_id: str, records: Iterable[LeaneRecord | dict[str, Any]], **opts: Any) -> dict[str, Any]:
    return {"role": "tool", "tool_call_id": str(tool_call_id), "content": encode(records, **opts)}


def anthropic_tool_result(tool_use_id: str, records: Iterable[LeaneRecord | dict[str, Any]], **opts: Any) -> dict[str, Any]:
    return {"type": "tool_result", "tool_use_id": str(tool_use_id), "content": encode(records, **opts)}


def starlette_or_json_response(
    records: Iterable[LeaneRecord | dict[str, Any]],
    *,
    accept_header: str | None = None,
    query_format: str | None = None,
    **opts: Any,
) -> tuple[str, str, dict[str, str]]:
    """Return `(body, media_type, headers)` ready for FastAPI/Starlette/Flask/stdlib HTTP."""
    fmt = http_negotiate(accept_header, query_format)
    recs = list(records)
    if fmt == "leane":
        return encode(recs, **opts), "text/vnd.leane; charset=utf-8", {"Vary": "Accept"}
    body = json.dumps({
        "status": "ok" if recs else "empty",
        "results": [r.__dict__ if isinstance(r, LeaneRecord) else r for r in recs],
    }, indent=2)
    return body, "application/json; charset=utf-8", {"Vary": "Accept"}
