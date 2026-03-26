"""
Support tickets, public contact, and wishlist.

Contact submission requires a reCAPTCHA token; pass it from a trusted host.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def list_support_tickets(
        page: int = 1,
        limit: int = 8,
        search: str | None = None,
        status: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """List support tickets visible to the caller (user or admin)."""
        return await request_json(
            "GET",
            "/api/v1/support",
            params={
                "page": page,
                "limit": min(limit, 8),
                "search": search,
                "status": status,
            },
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def get_support_ticket(
        ticket_id: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Fetch one ticket by UUID."""
        return await request_json(
            "GET",
            f"/api/v1/support/{ticket_id}",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def create_support_ticket(
        title: str,
        description: str | None = None,
        email: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Open a support ticket (authenticated)."""
        body: dict[str, Any] = {"title": title}
        if description:
            body["description"] = description
        if email:
            body["email"] = email
        return await request_json(
            "POST",
            "/api/v1/support",
            json_body=body,
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def submit_public_contact_message(
        full_name: str,
        email: str,
        message: str,
        recaptcha_token: str,
    ) -> dict[str, Any]:
        """
        Public marketing contact form. Requires a valid Google reCAPTCHA token
        produced server-side or by an integrated client.
        """
        return await request_json(
            "POST",
            "/api/v1/contact",
            json_body={
                "fullName": full_name,
                "email": email,
                "message": message,
                "recaptchaToken": recaptcha_token,
            },
            require_auth=False,
        )

    @mcp.tool()
    async def list_wishlist_templates(
        page: int = 1,
        limit: int = 8,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Saved templates for the signed-in user."""
        return await request_json(
            "GET",
            "/api/v1/wishlist",
            params={"page": page, "limit": min(limit, 8)},
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def list_locations_countries() -> dict[str, Any]:
        """Countries for address pickers (public endpoint)."""
        return await request_json(
            "GET",
            "/api/v1/locations/countries",
            require_auth=False,
        )
