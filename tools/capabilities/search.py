"""
Capability-based search tools.

We keep it to 2 tools:
- `search_global` for categories+templates
- `search_top_terms` for discovery UX
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def search_global(query: str, *, per_section_limit: int = 8) -> dict[str, Any]:
        """
        Global search across categories and templates.
        Public endpoint.
        """
        return await request_json(
            "GET",
            "/api/v1/search",
            params={"q": query, "limit": min(per_section_limit, 8)},
            require_auth=False,
        )

    @mcp.tool()
    async def search_top_terms(*, limit: int = 8) -> dict[str, Any]:
        """Top/trending search terms (public)."""
        return await request_json(
            "GET",
            "/api/v1/search/top",
            params={"limit": min(limit, 8)},
            require_auth=False,
        )

