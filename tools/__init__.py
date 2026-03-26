"""
Register *capability* tools for MCP.

Important: This project intentionally exposes ~15–20 tools total.
We avoid one-tool-per-endpoint because large tool surfaces hurt LLM tool selection,
increase latency, and bloat context.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from tools.capabilities import auth as auth_caps
from tools.capabilities import search as search_caps
from tools.capabilities import storage as storage_caps
from tools.capabilities import templates as templates_caps
from tools.capabilities import users as users_caps


def register_tools(mcp: FastMCP) -> None:
    """Attach the curated capability tools to the FastMCP server instance."""
    auth_caps.register(mcp)
    users_caps.register(mcp)
    templates_caps.register(mcp)
    search_caps.register(mcp)
    storage_caps.register(mcp)
