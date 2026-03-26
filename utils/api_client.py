"""
Central async HTTP client for the MazelTov REST API.

Design decisions:
- Single shared `httpx.AsyncClient` per process (connection pooling, keep-alive).
- Retries: transient network errors and HTTP 502/503/504 with bounded backoff.
- JWT: optional per-call override so the MCP host can inject tokens without
  restarting the server; falls back to `MAZELTOV_API_ACCESS_TOKEN`.
- `lang` / `timezone` headers match optional OpenAPI apiKey security schemes.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from utils.config import get_settings
from utils.responses import err, from_backend_json

logger = logging.getLogger(__name__)

_shared_client: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    global _shared_client
    if _shared_client is None:
        s = get_settings()
        _shared_client = httpx.AsyncClient(
            base_url=s.api_base_url.rstrip("/"),
            timeout=httpx.Timeout(s.request_timeout_seconds),
            headers={
                "Accept": "application/json",
                "User-Agent": "mazel-tov-mcp-server/1.0",
            },
            follow_redirects=False,
        )
    return _shared_client


def _resolve_token(access_token: str | None) -> str | None:
    if access_token:
        return access_token.strip()
    return get_settings().api_access_token


def _build_headers(
    *,
    access_token: str | None,
    require_auth: bool,
) -> dict[str, str]:
    s = get_settings()
    headers: dict[str, str] = {
        "lang": s.lang,
        "timezone": s.timezone,
    }
    token = _resolve_token(access_token)
    if require_auth:
        if not token:
            raise ValueError(
                "Missing JWT: pass `access_token` on the tool or set MAZELTOV_API_ACCESS_TOKEN",
            )
        headers["Authorization"] = f"Bearer {token}"
    return headers


async def request_json(
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    access_token: str | None = None,
    require_auth: bool = True,
) -> dict[str, Any]:
    """
    Perform one HTTP call and return the normalized MCP envelope dict.
    """
    s = get_settings()
    max_items = s.max_response_items
    clean_params = {k: v for k, v in (params or {}).items() if v is not None}

    try:
        headers = _build_headers(access_token=access_token, require_auth=require_auth)
    except ValueError as e:
        return err(str(e), None)

    client = _client()
    last_transport_error: str | None = None

    for attempt in range(s.max_retries):
        try:
            response = await client.request(
                method.upper(),
                path if path.startswith("/") else f"/{path}",
                headers=headers,
                json=json_body,
                params=clean_params or None,
            )
        except (
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.RemoteProtocolError,
        ) as e:
            last_transport_error = repr(e)
            logger.warning("retryable transport error (attempt %s): %s", attempt + 1, e)
            await asyncio.sleep(0.3 * (2**attempt))
            continue

        if response.status_code in (502, 503, 504) and attempt < s.max_retries - 1:
            logger.warning(
                "retryable HTTP %s (attempt %s)",
                response.status_code,
                attempt + 1,
            )
            await asyncio.sleep(0.3 * (2**attempt))
            continue

        body: Any
        ct = response.headers.get("content-type", "")
        if "application/json" in ct and response.content:
            try:
                body = response.json()
            except ValueError:
                body = {"_parse_error": response.text[:2000]}
        elif response.content:
            body = {"_raw_text": response.text[:2000]}
        else:
            body = None

        return from_backend_json(body, status_code=response.status_code, max_items=max_items)

    return err(
        f"Upstream request failed after retries (base URL: {s.api_base_url})",
        last_transport_error,
    )


async def close_client() -> None:
    """Optional graceful shutdown for tests or embedded runs."""
    global _shared_client
    if _shared_client is not None:
        await _shared_client.aclose()
        _shared_client = None
