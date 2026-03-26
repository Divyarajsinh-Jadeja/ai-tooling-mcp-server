"""
Authentication & session capabilities (maps to `/api/v1/auth/*` and health).

These are higher-level than raw routes: names describe user intent, not Nest paths.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from utils.api_client import request_json


def register(mcp: FastMCP) -> None:
    @mcp.tool()
    async def check_api_health() -> dict[str, Any]:
        """
        Verify connectivity to the MazelTov API (database-backed health check).
        Use before other tools when diagnosing connectivity or outages.
        """
        return await request_json(
            "GET",
            "/api/v1/health",
            require_auth=False,
        )

    @mcp.tool()
    async def register_account(
        name: str,
        email: str,
        password: str,
    ) -> dict[str, Any]:
        """
        Start a new user registration: sends a 6-digit OTP to the email.
        Next step: verify_email_signup with the OTP.
        """
        return await request_json(
            "POST",
            "/api/v1/auth/signup",
            json_body={"name": name, "email": email, "password": password},
            require_auth=False,
        )

    @mcp.tool()
    async def verify_email_signup(
        otp: str,
        email: str | None = None,
        token: str | None = None,
    ) -> dict[str, Any]:
        """
        Complete signup using the OTP from email. Provide either `email` or a
        64-char `token` from the verification deep link (not both required).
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
    async def resend_signup_otp(
        email: str,
        registered_email: str | None = None,
    ) -> dict[str, Any]:
        """Resend the signup OTP to an email (optionally correcting the address)."""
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
    async def login_user(
        email: str,
        password: str,
        remember: bool = False,
    ) -> dict[str, Any]:
        """
        Sign in as a normal user (role `user`). Admins must use the admin login API.
        Returns tokens inside `data` when successful.
        """
        return await request_json(
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": password, "remember": remember},
            require_auth=False,
        )

    @mcp.tool()
    async def refresh_session(refresh_token: str) -> dict[str, Any]:
        """Exchange a refresh token for a new access/refresh token pair."""
        return await request_json(
            "POST",
            "/api/v1/auth/refresh",
            json_body={"refreshToken": refresh_token},
            require_auth=False,
        )

    @mcp.tool()
    async def logout_session(access_token: str | None = None) -> dict[str, Any]:
        """Invalidate the current session (requires bearer JWT)."""
        return await request_json(
            "POST",
            "/api/v1/auth/logout",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def get_current_user(access_token: str | None = None) -> dict[str, Any]:
        """Return the authenticated user record from JWT claims (same as /auth/me)."""
        return await request_json(
            "GET",
            "/api/v1/auth/me",
            access_token=access_token,
            require_auth=True,
        )

    @mcp.tool()
    async def change_password(
        new_password: str,
        old_password: str | None = None,
        access_token: str | None = None,
    ) -> dict[str, Any]:
        """Change password for the logged-in user."""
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

    @mcp.tool()
    async def request_password_reset(email: str) -> dict[str, Any]:
        """Send a password-reset link to the email."""
        return await request_json(
            "POST",
            "/api/v1/auth/forgot-password",
            json_body={"email": email},
            require_auth=False,
        )

    @mcp.tool()
    async def reset_password_with_token(
        token: str,
        password: str,
    ) -> dict[str, Any]:
        """Set a new password using the reset token from the email link."""
        return await request_json(
            "POST",
            "/api/v1/auth/reset-password",
            json_body={"token": token, "password": password},
            require_auth=False,
        )

    @mcp.tool()
    async def sign_in_with_google_id_token(id_token: str) -> dict[str, Any]:
        """Exchange a Google ID token (client-side sign-in) for a session."""
        return await request_json(
            "POST",
            "/api/v1/auth/google",
            json_body={"idToken": id_token},
            require_auth=False,
        )
