"""
Separate FastMCP instance for the Office Manager demo (SQLite).

Important:
- This is intentionally isolated from production MCP tools to avoid name collisions
  (e.g. login_user already exists in production tools).
- Mounted under /demo/* in HTTP mode only.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from tools.demo import register as register_demo_tools


_DEMO_INSTRUCTIONS = """
You are connected to a demo Office Manager system backed by a local SQLite database.

Entities:
- users
- employees
- tasks

All tool outputs are normalized: { status, data, message }.
""".strip()


demo_mcp = FastMCP(
    "office-manager-demo",
    instructions=_DEMO_INSTRUCTIONS,
)

register_demo_tools(demo_mcp)

