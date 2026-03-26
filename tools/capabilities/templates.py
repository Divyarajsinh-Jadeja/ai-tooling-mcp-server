"""
Capability-based template tools.

We keep tool count low by combining related reads/writes:
- `templates_discover` can fetch featured templates AND categories in one call set.
- `template_open` loads template details and records it in recently-viewed.
- `wishlist_manage` handles list/add/remove in one tool.
"""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json
from utils.responses import err, ok
from utils.config import get_settings


def _merge_ok(results: dict[str, Any], message: str) -> dict[str, Any]:
    s = get_settings()
    return ok(results, message, max_items=s.max_response_items)


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def templates_discover(
        *,
        page: int = 1,
        limit: int = 8,
        category_id: str | None = None,
        template_type: str | None = None,
        size: str | None = None,
        language: str | None = None,
        include_categories: bool = True,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Discover templates for browsing UX.

        Combines:
        - featured templates (paginated)
        - categories grouped by type (optional)
        """
        results: dict[str, Any] = {}

        featured = await request_json(
            "GET",
            "/api/v1/templates/featured",
            params={
                "page": page,
                "limit": min(limit, 8),
                "category_id": category_id,
                "type": template_type,
                "size": size,
                "language": language,
            },
            access_token=access_token,
            require_auth=True,
        )
        if featured.get("status") == "error":
            return featured
        results["featured_templates"] = featured.get("data")

        if include_categories:
            cats = await request_json(
                "GET",
                "/api/v1/categories/all",
                access_token=access_token,
                require_auth=True,
            )
            if cats.get("status") == "error":
                return cats
            results["categories"] = cats.get("data")

        return _merge_ok(results, "Discovery data fetched.")

    @mcp.tool()
    async def template_open(
        template_id: str,
        *,
        record_recent: bool = True,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Open a template: fetch full details and (optionally) add it to recently viewed.

        This is intentionally a multi-step capability so callers don't forget to record usage.
        """
        detail = await request_json(
            "GET",
            f"/api/v1/templates/{template_id}",
            access_token=access_token,
            require_auth=True,
        )
        if detail.get("status") == "error":
            return detail

        out: dict[str, Any] = {"template": detail.get("data")}

        if record_recent:
            rec = await request_json(
                "POST",
                "/api/v1/recently-viewed",
                json_body={"template_ids": [template_id]},
                access_token=access_token,
                require_auth=True,
            )
            # The POST uses a slightly different envelope per spec; we normalize anyway.
            out["recently_viewed_recorded"] = rec.get("status") == "success"
            out["recently_viewed_result"] = rec.get("data") if rec.get("status") == "success" else rec

        return _merge_ok(out, "Template loaded.")

    @mcp.tool()
    async def templates_recently_viewed(*, access_token: str | None = None) -> dict[str, Any]:
        """Get the user's recently viewed templates."""
        return await request_json(
            "GET",
            "/api/v1/recently-viewed",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def wishlist_manage(
        action: Literal["list", "add", "remove"],
        *,
        template_id: str | None = None,
        page: int = 1,
        limit: int = 8,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Wishlist capability.

        - list: returns wishlist items (paginated)
        - add: requires template_id
        - remove: requires template_id
        """
        if action == "list":
            return await request_json(
                "GET",
                "/api/v1/wishlist",
                params={"page": page, "limit": min(limit, 8)},
                access_token=access_token,
                require_auth=True,
            )

        if not template_id:
            return err("template_id is required for add/remove.", {"action": action})

        if action == "add":
            return await request_json(
                "POST",
                "/api/v1/wishlist",
                json_body={"template_id": template_id},
                access_token=access_token,
                require_auth=True,
            )

        if action == "remove":
            return await request_json(
                "DELETE",
                f"/api/v1/wishlist/{template_id}",
                access_token=access_token,
                require_auth=True,
            )

        return err("Unknown action.", {"action": action})

