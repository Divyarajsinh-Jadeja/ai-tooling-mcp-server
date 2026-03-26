"""
Orders, purchases, and subscription checkout — revenue-critical flows.

Tools wrap DTOs with explicit field names so the model does not guess JSON shapes.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def get_my_subscriptions(access_token: str | None = None) -> dict[str, Any]:
        """Return the caller's subscription rows (active/history)."""
        return await request_json(
            "GET",
            "/api/v1/subscriptions/me",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def start_subscription_checkout(
        plan_id: str,
        coupon_code: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Start a subscription purchase (Stripe checkout / client secret in `data`).
        """
        body: dict[str, Any] = {"plan_id": plan_id}
        if coupon_code:
            body["coupon_code"] = coupon_code
        return await request_json(
            "POST",
            "/api/v1/subscriptions/checkout",
            json_body=body,
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def estimate_print_order_price(
        user_template_id: str,
        quantity: str,
        coupon_code: str | None = None,
        paper_id: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Price estimate for printing a purchased template. `quantity` is passed as a
        string to match the API query contract.
        """
        return await request_json(
            "GET",
            "/api/v1/orders/price-estimate",
            params={
                "user_template_id": user_template_id,
                "quantity": quantity,
                "coupon_code": coupon_code,
                "paper_id": paper_id,
            },
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def list_my_orders(
        page: int = 1,
        limit: int = 8,
        status: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Current user's orders with pagination and optional status filter."""
        return await request_json(
            "GET",
            "/api/v1/orders/my-orders",
            params={
                "page": page,
                "limit": min(limit, 8),
                "status": status,
            },
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def get_order_details(
        order_id: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Fetch a single order by UUID."""
        return await request_json(
            "GET",
            f"/api/v1/orders/{order_id}",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def get_order_status(
        order_id: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Lightweight status lookup for tracking."""
        return await request_json(
            "GET",
            f"/api/v1/orders/{order_id}/status",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def cancel_my_order(
        order_id: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Cancel a pending order owned by the caller."""
        return await request_json(
            "POST",
            f"/api/v1/orders/{order_id}/cancel",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def place_print_order(
        user_template_id: str,
        quantity: float,
        shipping_address: str,
        city: str | None = None,
        state: str | None = None,
        zipcode: str | None = None,
        notes: str | None = None,
        coupon_code: str | None = None,
        paper_id: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Place a print order (creates Stripe PaymentIntent). Requires shipping_address.
        """
        body: dict[str, Any] = {
            "user_template_id": user_template_id,
            "quantity": quantity,
            "shipping_address": shipping_address,
        }
        for key, val in (
            ("city", city),
            ("state", state),
            ("zipcode", zipcode),
            ("notes", notes),
            ("coupon_code", coupon_code),
            ("paper_id", paper_id),
        ):
            if val is not None:
                body[key] = val
        return await request_json(
            "POST",
            "/api/v1/orders",
            json_body=body,
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def calculate_purchase_price(
        user_template_id: str,
        include_music: bool | None = None,
        include_envelope: bool | None = None,
        include_rsvp: bool | None = None,
        coupon_code: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """
        Quote a template purchase price with optional add-ons (music, envelope, RSVP).
        """
        payload: dict[str, Any] = {"user_template_id": user_template_id}
        if include_music is not None:
            payload["include_music"] = include_music
        if include_envelope is not None:
            payload["include_envelope"] = include_envelope
        if include_rsvp is not None:
            payload["include_rsvp"] = include_rsvp
        if coupon_code:
            payload["coupon_code"] = coupon_code
        return await request_json(
            "POST",
            "/api/v1/purchases/calculate-price",
            json_body=payload,
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def list_my_purchases(access_token: str | None = None) -> dict[str, Any]:
        """Purchases for the signed-in user."""
        return await request_json(
            "GET",
            "/api/v1/purchases/my-purchases",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def get_purchase_details(
        purchase_id: str,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Single purchase record by UUID."""
        return await request_json(
            "GET",
            f"/api/v1/purchases/{purchase_id}",
            access_token=access_token,
            require_auth=True,
        )
