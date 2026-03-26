"""
Discovery: templates, categories, and global search.

Production-ready MCP tools:
- Normalized responses
- Error handling
- Truncation
- LLM-friendly structure
"""

from __future__ import annotations
from typing import Any

from mcp.server.fastmcp import FastMCP
from utils.api_client import request_json
from utils.truncate import truncate_list


def success_response(data: Any, message: str) -> dict[str, Any]:
    return {
        "status": "success",
        "data": data,
        "count": len(data) if isinstance(data, list) else None,
        "message": message,
    }


def error_response(message: str, error: Exception) -> dict[str, Any]:
    return {
        "status": "error",
        "message": message,
        "details": str(error),
    }


def _pass_through_request_error(envelope: dict[str, Any]) -> dict[str, Any] | None:
    """
    `utils.api_client.request_json` never raises; it returns {status, data, message}.
    On transport/DNS/HTTP failures, status is \"error\" — return that to the LLM as-is
    (do not wrap it as success).
    """
    if envelope.get("status") == "error":
        return envelope
    return None


def register(mcp: FastMCP) -> None:

    @mcp.tool()
    async def list_subscription_plans(
        category: str | None = None,
    ) -> dict[str, Any]:
        """
        Get available subscription plans.

        Use when:
        - User wants pricing info
        - Plans comparison
        """
        try:
            data = await request_json(
                "GET",
                "/api/v1/subscriptions/plans",
                params={"category": category},
                require_auth=False,
            )
            if (err_body := _pass_through_request_error(data)) is not None:
                return err_body

            plans = truncate_list(data.get("data", data), 5)

            return success_response(
                plans,
                "Subscription plans fetched successfully"
            )

        except Exception as e:
            return error_response("Failed to fetch subscription plans", e)

    @mcp.tool()
    async def browse_featured_templates(
        page: int = 1,
        limit: int = 8,
        category_id: str | None = None,
        template_type: str | None = None,
        size: str | None = None,
        language: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Get trending/featured templates.

        Use when:
        - User wants recommendations
        - Browsing inspiration
        """
        try:
            data = await request_json(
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
            if (err_body := _pass_through_request_error(data)) is not None:
                return err_body

            templates = truncate_list(data.get("data", data), 5)

            return {
                "status": "success",
                "data": templates,
                "count": len(templates),
                "message": "Top featured templates fetched",
                "insight": "These templates are trending among users",
            }

        except Exception as e:
            return error_response("Failed to fetch featured templates", e)

    @mcp.tool()
    async def get_template_details(
        template_id: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Get full template details.

        Use when:
        - User selects a template
        - Needs full info before purchase/use
        """
        try:
            data = await request_json(
                "GET",
                f"/api/v1/templates/{template_id}",
                access_token=access_token,
                require_auth=True,
            )
            if (err_body := _pass_through_request_error(data)) is not None:
                return err_body

            return success_response(
                data.get("data", data),
                "Template details fetched"
            )

        except Exception as e:
            return error_response("Failed to fetch template details", e)

    @mcp.tool()
    async def browse_categories_for_filters(
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Get categories for filtering templates.
        """
        try:
            data = await request_json(
                "GET",
                "/api/v1/categories/all",
                access_token=access_token,
                require_auth=True,
            )
            if (err_body := _pass_through_request_error(data)) is not None:
                return err_body

            categories = truncate_list(data.get("data", data), 10)

            return success_response(
                categories,
                "Categories fetched for filtering"
            )

        except Exception as e:
            return error_response("Failed to fetch categories", e)

    @mcp.tool()
    async def list_category_options_for_type(
        template_type: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Get category options based on template type.
        """
        try:
            data = await request_json(
                "GET",
                "/api/v1/categories/options",
                params={"type": template_type},
                access_token=access_token,
                require_auth=True,
            )
            if (err_body := _pass_through_request_error(data)) is not None:
                return err_body

            options = truncate_list(data.get("data", data), 10)

            return success_response(
                options,
                f"Category options for {template_type} fetched"
            )

        except Exception as e:
            return error_response("Failed to fetch category options", e)

    @mcp.tool()
    async def global_search(
        query: str,
        per_section_limit: int = 8,
    ) -> dict[str, Any]:
        """
        Search templates and categories.

        Use when:
        - User searches anything
        """
        try:
            data = await request_json(
                "GET",
                "/api/v1/search",
                params={"q": query, "limit": min(per_section_limit, 8)},
                require_auth=False,
            )
            if (err_body := _pass_through_request_error(data)) is not None:
                return err_body

            return {
                "status": "success",
                "data": data.get("data", data),
                "message": f"Search results for '{query}'",
                "insight": "Results include both templates and categories",
            }

        except Exception as e:
            return error_response("Search failed", e)

    @mcp.tool()
    async def popular_search_terms(
        limit: int = 8,
    ) -> dict[str, Any]:
        """
        Get trending search terms.
        """
        try:
            data = await request_json(
                "GET",
                "/api/v1/search/top",
                params={"limit": min(limit, 8)},
                require_auth=False,
            )
            if (err_body := _pass_through_request_error(data)) is not None:
                return err_body

            terms = truncate_list(data.get("data", data), 8)

            return success_response(
                terms,
                "Popular search terms fetched"
            )

        except Exception as e:
            return error_response("Failed to fetch popular searches", e)