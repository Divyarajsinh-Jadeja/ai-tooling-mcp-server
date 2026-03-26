"""
Truncate nested list payloads so tool outputs stay within a predictable token budget.

Any list longer than `max_items` is replaced with a small object that keeps the
first slice plus counts, so the model still knows results were clipped.
"""

from __future__ import annotations

from typing import Any


def truncate_response(payload: Any, max_items: int) -> Any:
    if max_items < 1:
        return payload
    if isinstance(payload, list):
        if len(payload) <= max_items:
            return [truncate_response(x, max_items) for x in payload]
        return {
            "_truncated": True,
            "_total": len(payload),
            "_returned": max_items,
            "items": [truncate_response(x, max_items) for x in payload[:max_items]],
        }
    if isinstance(payload, dict):
        return {k: truncate_response(v, max_items) for k, v in payload.items()}
    return payload


def truncate_list(payload: Any, max_items: int) -> Any:
    """Alias for tools that pass an explicit max list size."""
    return truncate_response(payload, max_items)
