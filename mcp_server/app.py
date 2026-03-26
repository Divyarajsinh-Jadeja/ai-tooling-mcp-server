"""
FastMCP application wiring.

FastMCP builds on Starlette/ASGI; we expose Streamable HTTP for FastAPI mounting
in `main.py` and stdio for local MCP clients (Cursor, Claude Desktop).
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from tools import register_tools

# Server metadata shown to MCP clients — keep high-level, not OpenAPI dump.
_MCP_INSTRUCTIONS = """
You are connected to the MazelTov invitation platform API through a small set of
high-level capabilities (not one tool per REST endpoint).

Key capabilities:
- Auth: auth_health_check, auth_signup_start, auth_signup_verify, auth_login, auth_refresh
- Users: user_me, user_profile_update, admin_user_directory
- Templates: templates_discover, template_open, templates_recently_viewed, wishlist_manage
- Search: search_global, search_top_terms
- Storage: storage_get_file_link, storage_upload_from_url

All tool outputs are normalized: { status, data, message }. Lists may be truncated.
""".strip()

mcp = FastMCP(
    "mazel-tov-platform",
    instructions=_MCP_INSTRUCTIONS,
)

register_tools(mcp)
