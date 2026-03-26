"""
Capability-based storage tools.

The OpenAPI storage GET may return:
- 302 redirect to signed URL (best for LLM/clients)
- 200 streamed bytes (not LLM-friendly)

So we expose:
- `storage_get_file_link`: tries to obtain a signed URL; if streaming, returns guidance.
- `storage_upload_from_url`: downloads a file from a URL, then uploads via multipart.
"""

from __future__ import annotations

import mimetypes
from typing import Any
from urllib.parse import urlparse

import httpx
from mcp.server.fastmcp import FastMCP

from utils.config import get_settings
from utils.responses import err, from_backend_json, ok


async def _auth_headers(access_token: str | None) -> dict[str, str] | None:
    s = get_settings()
    token = (access_token or s.api_access_token or "").strip()
    if not token:
        return None
    return {"Authorization": f"Bearer {token}", "lang": s.lang, "timezone": s.timezone}


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def storage_get_file_link(
        reference: str,
        *,
        version: int | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Get a downloadable link for a stored document.

        If the backend returns a 302, we surface the Location as `signed_url`.
        If the backend streams bytes (200), we do NOT return raw bytes; we return guidance.
        """
        s = get_settings()
        headers = await _auth_headers(access_token)
        if headers is None:
            return err("Missing JWT: pass access_token or set MAZELTOV_API_ACCESS_TOKEN", None)

        async with httpx.AsyncClient(
            base_url=s.api_base_url.rstrip("/"),
            timeout=httpx.Timeout(s.request_timeout_seconds),
            follow_redirects=False,
            headers={"Accept": "*/*", "User-Agent": "mazel-tov-mcp-server/1.0"},
        ) as client:
            try:
                resp = await client.get(
                    f"/api/v1/files/document/{reference}",
                    params={"version": version} if version is not None else None,
                    headers=headers,
                )
            except (httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as e:
                return err(
                    f"Storage request failed (base URL: {s.api_base_url})",
                    repr(e),
                )

        if resp.status_code == 302:
            loc = resp.headers.get("location") or resp.headers.get("Location")
            if not loc:
                return err("Redirect response missing Location header.", None)
            return ok(
                {"signed_url": loc, "reference": reference, "version": version},
                "Signed URL generated.",
                max_items=s.max_response_items,
            )

        if resp.status_code == 200:
            return err(
                "File is streamed by backend (bytes). This tool only returns signed URLs.",
                {"reference": reference, "version": version, "hint": "Try again later or ask admin to enable signed URLs."},
            )

        # Try to map JSON error envelopes if any
        body: Any = None
        ct = resp.headers.get("content-type", "")
        if "application/json" in ct and resp.content:
            try:
                body = resp.json()
            except ValueError:
                body = {"_parse_error": resp.text[:2000]}
        elif resp.content:
            body = {"_raw_text": resp.text[:2000]}

        return from_backend_json(body, status_code=resp.status_code, max_items=s.max_response_items)

    @mcp.tool()
    async def storage_upload_from_url(
        source_url: str,
        *,
        filename: str | None = None,
        reference: str | None = None,
        container_source: str | None = None,
        container_source_id: str | None = None,
        container_source_type: str | None = None,
        access_token: str | None = None,
        max_bytes: int = 8_000_000,
    ) -> dict[str, Any]:
        """
        Upload a document by fetching it from `source_url` and sending multipart upload.

        This avoids exposing raw multipart file upload to the LLM.
        """
        s = get_settings()
        headers = await _auth_headers(access_token)
        if headers is None:
            return err("Missing JWT: pass access_token or set MAZELTOV_API_ACCESS_TOKEN", None)

        parsed = urlparse(source_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return err("source_url must be http(s) URL.", {"source_url": source_url})

        # 1) Download
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(s.request_timeout_seconds)) as dl:
                r = await dl.get(source_url, follow_redirects=True)
                r.raise_for_status()
                content = r.content
                if len(content) > max_bytes:
                    return err("Downloaded file is too large.", {"bytes": len(content), "max_bytes": max_bytes})
                content_type = r.headers.get("content-type", "application/octet-stream")
        except httpx.HTTPError as e:
            return err("Failed to download source_url.", repr(e))

        # 2) Upload multipart
        use_name = filename or (parsed.path.split("/")[-1] if parsed.path else "upload.bin") or "upload.bin"
        guessed = mimetypes.guess_type(use_name)[0] or content_type or "application/octet-stream"

        data: dict[str, str] = {}
        if reference:
            data["reference"] = reference
        if container_source:
            data["containerSource"] = container_source
        if container_source_id:
            data["containerSourceId"] = container_source_id
        if container_source_type:
            data["containerSourceType"] = container_source_type

        try:
            async with httpx.AsyncClient(
                base_url=s.api_base_url.rstrip("/"),
                timeout=httpx.Timeout(s.request_timeout_seconds),
                headers={"User-Agent": "mazel-tov-mcp-server/1.0"},
            ) as up:
                resp = await up.post(
                    "/api/v1/files/document/upload",
                    headers=headers,
                    data=data,
                    files={"file": (use_name, content, guessed)},
                )
        except httpx.HTTPError as e:
            return err("Upload failed (transport error).", repr(e))

        body: Any = None
        if resp.content:
            try:
                body = resp.json()
            except ValueError:
                body = {"_raw_text": resp.text[:2000]}
        return from_backend_json(body, status_code=resp.status_code, max_items=s.max_response_items)

