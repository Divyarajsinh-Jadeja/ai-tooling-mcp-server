"""
User directory & profile operations (admin lists and self-service profile).

These consolidate `/api/v1/users*` endpoints into intent-oriented tools.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def list_users_for_admin(
        page: int = 1,
        limit: int = 8,
        search: str | None = None,
        role: str | None = None,
        sort_by: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Admin: paginated user directory with optional search (name/email) and role filter.
        `limit` is capped by the server; responses are trimmed for LLM context.
        """
        return await request_json(
            "GET",
            "/api/v1/users",
            params={
                "page": page,
                "limit": min(limit, 8),
                "search": search,
                "role": role,
                "sortBy": sort_by,
            },
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def list_active_users_dropdown(
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Admin: compact label/value list of active users for dropdowns."""
        return await request_json(
            "GET",
            "/api/v1/users/list",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def get_user_details(
        user_id: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Admin: fetch a single user by UUID."""
        return await request_json(
            "GET",
            f"/api/v1/users/{user_id}",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def update_my_profile(
        name: str | None = None,
        address: str | None = None,
        country: str | None = None,
        state: str | None = None,
        city: str | None = None,
        zipcode: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Update the signed-in user's profile fields (partial update — only send fields to change).
        """
        payload = {k: v for k, v in {
            "name": name,
            "address": address,
            "country": country,
            "state": state,
            "city": city,
            "zipcode": zipcode,
        }.items() if v is not None}
        return await request_json(
            "PATCH",
            "/api/v1/users/profile",
            json_body=payload,
            access_token=access_token,
            require_auth=True,
        )
