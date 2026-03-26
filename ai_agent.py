"""
AI agent: OpenRouter (chat + tool calling) + HTTP MCP tool bridge.

Flow:
  user → LLM → (optional) tool calls → POST {MCP_HTTP_BASE}/tools/{name}
  → tool result as JSON → LLM → final natural-language reply.

Tools are discovered dynamically via GET {MCP_HTTP_BASE}/tools (no hardcoded tool list).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any
from urllib.parse import urlparse

import requests

from llm_client import create_async_client, get_default_model

logger = logging.getLogger(__name__)

_DEFAULT_SYSTEM = """You are a helpful assistant with access to backend tools.
When you call a tool, use accurate arguments. After a tool returns, summarize the outcome
in clear, friendly language for the user. If a tool fails, explain what went wrong
and what they can try next."""


class AIAgent:
    def __init__(
        self,
        *,
        mcp_base_url: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
    ) -> None:
        # MCP HTTP bridge (same host as `python main.py --mode http`).
        self.mcp_base = (
            mcp_base_url
            or os.environ.get("MCP_HTTP_BASE", "http://127.0.0.1:8000")
        ).rstrip("/")
        self.model = model or get_default_model()
        self._client = create_async_client()
        self.tools: list[dict[str, Any]] = []
        self.messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": system_prompt or os.environ.get(
                    "AGENT_SYSTEM_PROMPT",
                    _DEFAULT_SYSTEM,
                ),
            },
        ]
        self._mcp_timeout = float(os.environ.get("MCP_HTTP_TIMEOUT", "60"))
        self._max_tool_rounds = int(os.environ.get("AGENT_MAX_TOOL_ROUNDS", "15"))
        # Must match the GET path used successfully in refresh_tools (e.g. /tools or /api/mcp/tools).
        self._tool_http_prefix: str = "/tools"

    async def setup(self) -> None:
        """Load tool definitions from the MCP server (OpenAI `tools` format)."""
        await self.refresh_tools()

    async def refresh_tools(self) -> None:
        """
        Discover tools via GET (tries /tools, then /api/mcp/tools).

        A 404 on /tools usually means nothing is serving this project on `mcp_base`
        (wrong port or a different app). Match the port to `python main.py --mode http --port …`.
        """
        custom = os.environ.get("MCP_TOOLS_LIST_PATH", "").strip()
        paths = []
        if custom:
            paths.append(custom if custom.startswith("/") else f"/{custom}")
        paths.extend(["/tools", "/api/mcp/tools"])

        errors: list[str] = []
        for path in paths:
            url = f"{self.mcp_base}{path}"
            logger.info("Fetching MCP tools from %s", url)
            try:
                resp = await asyncio.to_thread(
                    requests.get,
                    url,
                    timeout=min(self._mcp_timeout, 30.0),
                )
            except requests.RequestException as e:
                errors.append(f"{url} → {e!s}")
                logger.warning("GET failed: %s", e)
                continue

            if resp.status_code == 404:
                errors.append(f"{url} → HTTP 404")
                continue
            if resp.status_code != 200:
                errors.append(f"{url} → HTTP {resp.status_code}")
                continue

            try:
                data = resp.json()
            except json.JSONDecodeError as e:
                errors.append(f"{url} → invalid JSON ({e})")
                continue

            tools = data.get("tools")
            if not isinstance(tools, list):
                errors.append(f"{url} → missing 'tools' array in JSON")
                continue

            self._tool_http_prefix = path.rstrip("/") or "/tools"
            self.tools = tools
            logger.info(
                "Registered %d MCP tools for the LLM (list endpoint: %s)",
                len(self.tools),
                path,
            )
            return

        self.tools = []
        err_text = "; ".join(errors)
        try:
            parsed = urlparse(self.mcp_base)
            # Default URL without explicit port → assume same default as `main.py` / agent (8000).
            if parsed.port is not None:
                port_guess = str(parsed.port)
            else:
                port_guess = "8000"
        except Exception:
            port_guess = "8000"

        refused = any(
            x in err_text
            for x in (
                "Connection refused",
                "Failed to establish",
                "Errno 61",
                "actively refused",
                "Name or service not known",
            )
        )

        if refused:
            lead = (
                "Connection refused — nothing is listening on this host/port yet.\n"
                "`run.py` needs the MCP server already running in another terminal.\n\n"
                f"  Terminal A:  python main.py --mode http --host 127.0.0.1 --port {port_guess}\n"
                f"  Terminal B:  export MCP_HTTP_BASE={self.mcp_base}\n"
                "                python run.py\n\n"
                "Wait until Terminal A shows \"Uvicorn running\" before starting Terminal B.\n\n"
            )
        else:
            lead = ""

        hint = (
            f"Could not load tools from the MCP HTTP bridge at {self.mcp_base}.\n"
            f"{lead}"
            "Checklist:\n"
            f"  1) Start this project’s HTTP server on the SAME port as MCP_HTTP_BASE, e.g.\n"
            f"       python main.py --mode http --host 127.0.0.1 --port {port_guess}\n"
            f"  2) Verify:\n"
            f"       curl -s {self.mcp_base}/healthz\n"
            "     Expect JSON with \"bridge\":\"mazel-tov-mcp\".\n"
            "  3) CLI only: export MCP_HTTP_BASE to match that server (web UI /api/chat does not need this).\n"
            f"Attempts: {err_text}"
        )
        raise RuntimeError(hint)

    def reset_memory(self) -> None:
        """Clear chat history except the system message."""
        sys = self.messages[0] if self.messages else None
        self.messages = [sys] if sys and sys.get("role") == "system" else []

    async def chat(self, user_text: str) -> str:
        """Append user message, run LLM loop with optional tool calls, return assistant text."""
        self.messages.append({"role": "user", "content": user_text})

        rounds = 0
        while rounds < self._max_tool_rounds:
            rounds += 1
            try:
                kwargs: dict[str, Any] = {
                    "model": self.model,
                    "messages": self.messages,
                }
                if self.tools:
                    kwargs["tools"] = self.tools
                    kwargs["tool_choice"] = "auto"

                completion = await self._client.chat.completions.create(**kwargs)
            except Exception as e:
                logger.exception("OpenRouter / chat completion failed")
                return (
                    "Sorry — the AI service failed to respond. "
                    f"Details: {type(e).__name__}: {e}"
                )

            choice = completion.choices[0]
            msg = choice.message

            # No tool calls — return final assistant reply
            if not msg.tool_calls:
                text = (msg.content or "").strip()
                self.messages.append(
                    {
                        "role": "assistant",
                        "content": msg.content,
                    }
                )
                return text or "(empty reply)"

            # Reconstruct assistant turn with tool_calls for the next model request
            assistant_entry: dict[str, Any] = {
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for tc in msg.tool_calls
                ],
            }
            self.messages.append(assistant_entry)

            for tc in msg.tool_calls:
                name = tc.function.name
                raw_args = tc.function.arguments or "{}"
                try:
                    args = json.loads(raw_args)
                    if not isinstance(args, dict):
                        args = {"_value": args}
                except json.JSONDecodeError as e:
                    logger.warning("Invalid JSON from model for tool %s: %s", name, e)
                    args = {
                        "_error": "invalid_json",
                        "_detail": str(e),
                        "_raw": raw_args[:4000],
                    }

                result = await self._invoke_mcp_tool(name, args)
                self.messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": self._tool_result_to_string(result),
                    }
                )

        return "Stopped: too many tool-calling rounds (safety limit)."

    async def _invoke_mcp_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        prefix = self._tool_http_prefix.strip("/")
        url = f"{self.mcp_base}/{prefix}/{name}"
        logger.info("MCP tool call: %s → %s", name, url)
        try:
            resp = await asyncio.to_thread(
                lambda: requests.post(
                    url,
                    json=arguments,
                    timeout=self._mcp_timeout,
                )
            )
        except requests.RequestException as e:
            logger.exception("MCP HTTP failed for %s", name)
            return {"ok": False, "error": str(e), "tool": name}

        try:
            body = resp.json()
        except json.JSONDecodeError:
            body = {
                "ok": False,
                "error": "non_json",
                "status_code": resp.status_code,
                "text": resp.text[:4000],
            }

        if not resp.ok:
            logger.warning("MCP tool %s returned HTTP %s: %s", name, resp.status_code, body)
        return body if isinstance(body, dict) else {"result": body}

    @staticmethod
    def _tool_result_to_string(result: dict[str, Any]) -> str:
        """Tool channel must be a string; keep JSON compact for the model."""
        try:
            return json.dumps(result, ensure_ascii=False, default=str)[:120000]
        except Exception:
            return str(result)[:120000]
