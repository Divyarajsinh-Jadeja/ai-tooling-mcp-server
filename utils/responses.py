"""
Normalized envelopes for every MCP tool.

The backend already returns `{ success, message, data, meta }`; we collapse that
into a single LLM-friendly shape and surface HTTP failures without raw tracebacks.
"""

from __future__ import annotations

import json
from typing import Any

from utils.truncate import truncate_response


def ok(data: Any, message: str = "OK", *, max_items: int) -> dict[str, Any]:
    return {
        "status": "success",
        "data": truncate_response(data, max_items),
        "message": message,
    }


def err(message: str, detail: Any = None) -> dict[str, Any]:
    return {
        "status": "error",
        "data": detail,
        "message": message,
    }


def from_backend_json(
    body: Any,
    *,
    status_code: int,
    max_items: int,
) -> dict[str, Any]:
    """Map HTTP JSON body into our envelope; handles MazelTov success and error envelopes."""
    if status_code >= 200 and status_code < 300:
        if body is None:
            return ok(None, "No content", max_items=max_items)
        if isinstance(body, dict) and body.get("success") is False:
            return _map_error_envelope(body)
        if isinstance(body, dict):
            if "data" in body or "message" in body:
                msg = str(body.get("message") or "Request completed")
                raw_data = body.get("data", body)
                return ok(raw_data, msg, max_items=max_items)
        return ok(body, "Request completed", max_items=max_items)

    if isinstance(body, dict):
        if body.get("success") is False or "error" in body:
            return _map_error_envelope(body)
        err_body = body.get("error") or body.get("errors")
        if isinstance(err_body, dict):
            inner = err_body.get("message") or err_body.get("code")
            if inner:
                return err(str(inner), err_body)
        msg = body.get("message")
        if msg:
            return err(str(msg), body)
    try:
        text = json.dumps(body) if body is not None else ""
    except (TypeError, ValueError):
        text = str(body)
    return err(f"HTTP {status_code}", text[:2000] if text else None)


def _map_error_envelope(body: dict[str, Any]) -> dict[str, Any]:
    """Normalize ApiErrorEnvelopeSwaggerDto: { success, error: { code, message, details } }."""
    inner = body.get("error")
    if isinstance(inner, dict):
        msg = inner.get("message") or inner.get("code") or "Request failed"
        return err(str(msg), inner)
    return err("Request failed", body)
