"""
OpenRouter client using the OpenAI Python SDK (OpenAI-compatible API).

OpenRouter base URL: https://openrouter.ai/api/v1
Required for rankings/attribution: send Referer and X-Title (see OpenRouter docs).
We read optional site URL from OPENROUTER_HTTP_REFERER (maps to the HTTP Referer header).
"""

from __future__ import annotations

import os
from functools import lru_cache

from openai import AsyncOpenAI

# OpenAI SDK is used against OpenRouter's compatible endpoint (not api.openai.com).
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Cost / latency default; override with OPENROUTER_MODEL.
DEFAULT_MODEL = "openai/gpt-4o-mini"


def _openrouter_extra_headers() -> dict[str, str]:
    """
    OpenRouter allows app attribution headers (see openrouter.ai/docs/requests):
    - HTTP-Referer
    - X-OpenRouter-Title (X-Title is also accepted)
    """
    referer = os.environ.get(
        "OPENROUTER_HTTP_REFERER",
        os.environ.get("HTTP_REFERER", "https://localhost"),
    )
    title = os.environ.get(
        "OPENROUTER_APP_TITLE",
        os.environ.get("X_TITLE", "MazelTov MCP Agent"),
    )
    return {
        # OpenRouter documented headers
        "HTTP-Referer": referer,
        "X-OpenRouter-Title": title,
        # Compatibility fallbacks
        "X-Title": title,
    }


def _require_api_key() -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. Export it or add it to your .env file.",
        )
    # Fail fast on common placeholders to avoid confusing 401s.
    if "..." in key or key.endswith("..."):
        raise RuntimeError(
            "OPENROUTER_API_KEY looks like a placeholder (contains '...'). Paste your real key from https://openrouter.ai/keys",
        )
    # Most keys are sk-or-v1-...; allow other prefixes but warn by failing only if clearly wrong.
    if not (key.startswith("sk-or-") or key.startswith("or-")):
        raise RuntimeError(
            "OPENROUTER_API_KEY does not look like an OpenRouter key. Get a key from https://openrouter.ai/keys",
        )
    return key


@lru_cache
def create_async_client() -> AsyncOpenAI:
    """
    Shared AsyncOpenAI client pointed at OpenRouter.

    Cached per process; restart the process if env vars change.
    """
    return AsyncOpenAI(
        base_url=OPENROUTER_BASE_URL,
        api_key=_require_api_key(),
        default_headers=_openrouter_extra_headers(),
        timeout=float(os.environ.get("OPENROUTER_TIMEOUT", "120")),
    )


def get_default_model() -> str:
    return os.environ.get("OPENROUTER_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
