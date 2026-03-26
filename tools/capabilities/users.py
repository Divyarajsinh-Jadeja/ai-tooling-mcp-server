"""
Capability-based user tools.

We deliberately avoid one-tool-per-route. Instead:
- `user_me` reads the authenticated identity (auth/me)
- `user_profile_update` updates self profile (users/profile)
- `admin_user_directory` supports list/get/update/delete via a single action tool
"""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json
from utils.responses import err


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def user_me(*, access_token: str | None = None) -> dict[str, Any]:
        """Get the current authenticated user (JWT required)."""
        return await request_json(
            "GET",
            "/api/v1/auth/me",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def user_profile_update(
        *,
        name: str | None = None,
        address: str | None = None,
        country: str | None = None,
        state: str | None = None,
        city: str | None = None,
        zipcode: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Update your profile fields (partial update)."""
        payload = {
            k: v
            for k, v in {
                "name": name,
                "address": address,
                "country": country,
                "state": state,
                "city": city,
                "zipcode": zipcode,
            }.items()
            if v is not None
        }
        if not payload:
            return err("No fields provided to update.", None)
        return await request_json(
            "PATCH",
            "/api/v1/users/profile",
            json_body=payload,
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def admin_user_directory(
        action: Literal["list", "get", "update", "delete"],
        *,
        user_id: str | None = None,
        page: int = 1,
        limit: int = 8,
        search: str | None = None,
        role: str | None = None,
        sort_by: str | None = None,
        updates: dict[str, Any] | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Admin capability for user management.

        - action=list: paginated list with optional search/role/sort
        - action=get: requires user_id
        - action=update: requires user_id + updates (dict)
        - action=delete: requires user_id
        """
        if action == "list":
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

        if not user_id:
            return err("user_id is required for this action.", {"action": action})

        if action == "get":
            return await request_json(
                "GET",
                f"/api/v1/users/{user_id}",
                access_token=access_token,
                require_auth=True,
            )

        if action == "update":
            if not updates or not isinstance(updates, dict):
                return err("updates (object) is required for update action.", None)
            return await request_json(
                "PATCH",
                f"/api/v1/users/{user_id}",
                json_body=updates,
                access_token=access_token,
                require_auth=True,
            )

        if action == "delete":
            return await request_json(
                "DELETE",
                f"/api/v1/users/{user_id}",
                access_token=access_token,
                require_auth=True,
            )

        return err("Unknown action.", {"action": action})

