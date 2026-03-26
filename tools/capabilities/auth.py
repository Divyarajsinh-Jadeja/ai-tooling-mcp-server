"""
Capability-based auth tools (NOT 1 tool per endpoint).

Design goals:
- Keep tool count small (LLM-friendly).
- Hide endpoint details behind intent-based functions.
- Always return normalized envelope: {status, data, message}.
- Prefer returning the backend envelope from `request_json` directly unless we
  are aggregating multiple calls.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json
from utils.responses import err


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def auth_health_check() -> dict[str, Any]:
        """Check backend health (DB connectivity)."""
        return await request_json("GET", "/api/v1/health", require_auth=False)

    @mcp.tool()
    async def auth_signup_start(name: str, email: str, password: str) -> dict[str, Any]:
        """Start signup (sends 6-digit OTP to email)."""
        return await request_json(
            "POST",
            "/api/v1/auth/signup",
            json_body={"name": name, "email": email, "password": password},
            require_auth=False,
        )

    @mcp.tool()
    async def auth_signup_verify(
        otp: str,
        *,
        email: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """
        Verify signup OTP. Provide either `email` (typical) or `token` (deep link).
        """
        body: dict[str, Any] = {"otp": otp}
        if email:
            body["email"] = email
        if token:
            body["token"] = token
        return await request_json(
            "POST",
            "/api/v1/auth/verify-signup",
            json_body=body,
            require_auth=False,
        )

    @mcp.tool()
    async def auth_signup_resend_otp(
        email: str,
        *,
        registered_email: str | None = None,
    ) -> dict[str, Any]:
        """
        Resend signup OTP. If user typed wrong email at signup, set `registered_email`
        to locate the account and `email` becomes the corrected address.
        """
        payload: dict[str, Any] = {"email": email}
        if registered_email:
            payload["registered_email"] = registered_email
        return await request_json(
            "POST",
            "/api/v1/auth/resend-otp",
            json_body=payload,
            require_auth=False,
        )

    @mcp.tool()
    async def auth_login(email: str, password: str, *, remember: bool = False) -> dict[str, Any]:
        """Login as a normal user. Returns tokens in `data`."""
        return await request_json(
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": password, "remember": remember},
            require_auth=False,
        )

    @mcp.tool()
    async def auth_refresh(refresh_token: str) -> dict[str, Any]:
        """Refresh access/refresh tokens."""
        return await request_json(
            "POST",
            "/api/v1/auth/refresh",
            json_body={"refreshToken": refresh_token},
            require_auth=False,
        )

    @mcp.tool()
    async def auth_logout(*, access_token: str | None = None) -> dict[str, Any]:
        """Logout (invalidate JWT)."""
        return await request_json(
            "POST",
            "/api/v1/auth/logout",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def auth_password_reset(
        *,
        email: str | None = None,
        token: str | None = None,
        new_password: str | None = None,
    ) -> dict[str, Any]:
        """
        Password reset capability.

        - If `email` is provided: request a reset link (sends email).
        - If `token` + `new_password` are provided: confirm reset and set password.
        """
        if email and (token or new_password):
            return err("Provide either email OR token+new_password, not both.", None)

        if email:
            return await request_json(
                "POST",
                "/api/v1/auth/forgot-password",
                json_body={"email": email},
                require_auth=False,
            )

        if token and new_password:
            return await request_json(
                "POST",
                "/api/v1/auth/reset-password",
                json_body={"token": token, "password": new_password},
                require_auth=False,
            )

        return err(
            "Invalid input. Use email (request reset) OR token+new_password (confirm reset).",
            {"email": bool(email), "token": bool(token), "new_password": bool(new_password)},
        )

    @mcp.tool()
    async def auth_change_password(
        new_password: str,
        *,
        old_password: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Change password for logged-in user."""
        body: dict[str, Any] = {"newPassword": new_password}
        if old_password is not None:
            body["oldPassword"] = old_password
        return await request_json(
            "PATCH",
            "/api/v1/auth/change-password",
            json_body=body,
            access_token=access_token,
            require_auth=True,
        )

