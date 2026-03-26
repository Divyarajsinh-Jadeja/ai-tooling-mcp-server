"""
Demo-only MCP tools: AI Office Manager (SQLite).

This package is intentionally isolated from production tools. It does not call the
real backend and does not modify existing routes or logic.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from tools.demo.sqlite_tools import register as register_demo_tools


def register(mcp: FastMCP) -> None:
    register_demo_tools(mcp)

