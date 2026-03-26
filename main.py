"""
Entrypoint for the MazelTov MCP server.

Run modes:
- stdio (default): `python main.py` — used by most MCP hosts.
- http: `python main.py --mode http` — FastAPI + Streamable HTTP on `/mcp`.

Environment (see `utils/config.py`):
- MAZELTOV_API_BASE_URL — backend origin (required for real calls).
- MAZELTOV_API_ACCESS_TOKEN — default JWT for authenticated tools.
- MAZELTOV_MAX_RESPONSE_ITEMS — cap list sizes (default 8).
"""

from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv

# Same as `run.py`: load project `.env` before AIAgent/llm_client read OPENROUTER_* / MCP_*.
_PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(_PROJECT_ROOT / ".env")

import argparse
import errno
import logging
from typing import Any

import uvicorn
from fastapi import Body, FastAPI, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi import APIRouter

from mcp.server.fastmcp.exceptions import ToolError

from mcp_server.app import mcp
from mcp_server.demo_app import demo_mcp
from ai_agent import AIAgent
from demo_db.database import db_conn, query_all

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

_DEMO_CHAT_SYSTEM_PROMPT = (
    "You are an Office Manager assistant. "
    "Always reply in plain text only. "
    "Do not use markdown, bullet points, numbered lists, headings, tables, or code blocks. "
    "Keep responses clear, concise, and human-friendly."
)


def _serialize_tool_result(result: Any) -> Any:
    """Make MCP tool outputs JSON-safe for HTTP responses."""
    if result is None:
        return None
    # FastMCP can return (content_blocks, structured_dict) tuples depending on conversion.
    if isinstance(result, tuple):
        return [_serialize_tool_result(x) for x in result]
    if isinstance(result, dict):
        return result
    if isinstance(result, list):
        out: list[Any] = []
        for item in result:
            if hasattr(item, "model_dump"):
                out.append(item.model_dump(mode="json"))
            elif hasattr(item, "text"):
                out.append({"type": "text", "text": getattr(item, "text", "")})
            else:
                out.append(str(item))
        return out
    if hasattr(result, "model_dump"):
        return result.model_dump(mode="json")
    return str(result)


def _mcp_public_base(request: Request) -> str:
    """
    Scheme + host + port for this running server.

    The AI agent must call GET /tools on the same origin as this process. The CLI
    default in ai_agent (port 8000) breaks when users run e.g. --port 8765 unless
    MCP_HTTP_BASE is set; deriving from the request fixes that for /api/chat.
    """
    return str(request.base_url).rstrip("/")


def _prefer_structured_result(payload: Any) -> Any:
    """
    For HTTP callers we prefer the structured dict output over content blocks.
    FastMCP sometimes returns: [ [TextContent...], {structured_dict} ].
    """
    if isinstance(payload, list) and len(payload) == 2 and isinstance(payload[1], dict):
        return payload[1]
    return payload


def create_http_app() -> FastAPI:
    """
    FastAPI app that mounts the MCP Streamable HTTP transport.

    Also exposes REST helpers for the LLM agent (`ai_agent.py`):
    - GET /tools — OpenAI-compatible tool definitions (discovered from FastMCP).
    - POST /tools/{tool_name} — invoke a tool with a JSON object body.

    Design: keeps room for extra routes (metrics, probes) without mixing them
    into the MCP session protocol.
    """
    app = FastAPI(title="MazelTov MCP Bridge", version="1.0.0")

    # UI may be on another port (`serve_ui.py`). Use permissive CORS so browsers
    # don't block POST /api/chat (custom headers trigger preflight).
    # No cookies — X-Session-Id is a header, so allow_credentials=False + * is safe for dev.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "bridge": "mazel-tov-mcp", "tools_get": "/tools"}

    @app.get("/")
    async def root() -> dict[str, str]:
        """Helps verify you hit this app (not another server on the same port)."""
        return {
            "service": "mazel-tov-mcp-bridge",
            "health": "/healthz",
            "list_tools": "/tools",
            "list_tools_alt": "/api/mcp/tools",
            "mcp_transport": "/mcp",
            "ui": "/ui",
            "demo_list_tools": "/demo/tools",
            "demo_mcp_transport": "/demo/mcp",
            "demo_ui": "/demo/ui",
            "ui_separate_port": "python serve_ui.py (see project root)",
        }

    # -----------------------
    # Web UI (ChatGPT-like)
    # -----------------------
    app.mount("/ui", StaticFiles(directory="ui", html=True), name="ui")
    app.mount("/demo/ui", StaticFiles(directory="demo_ui", html=True), name="demo_ui")

    # Demo UI: separate agent sessions & tool surface under /demo/*
    _demo_agents: dict[tuple[str, str], AIAgent] = {}

    async def _get_demo_agent(session_id: str, mcp_base: str) -> AIAgent:
        key = (session_id, mcp_base)
        agent = _demo_agents.get(key)
        if agent is None:
            # Point the agent to /demo tool bridge so it only sees demo tools.
            agent = AIAgent(
                mcp_base_url=f"{mcp_base}/demo",
                system_prompt=_DEMO_CHAT_SYSTEM_PROMPT,
            )
            await agent.setup()
            _demo_agents[key] = agent
        return agent

    @app.post("/demo/api/chat")
    async def demo_ui_chat(
        request: Request,
        body: dict[str, Any] = Body(default_factory=dict),
        x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    ) -> JSONResponse:
        session_id = (x_session_id or "").strip()
        if not session_id:
            return JSONResponse({"ok": False, "error": "Missing X-Session-Id header"}, status_code=400)
        msg = str(body.get("message") or "").strip()
        if not msg:
            return JSONResponse({"ok": False, "error": "Missing message"}, status_code=400)
        try:
            agent = await _get_demo_agent(session_id, _mcp_public_base(request))
            reply = await agent.chat(msg)
            return JSONResponse({"ok": True, "reply": reply})
        except Exception as e:
            logger.exception("demo ui chat failed")
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/demo/api/reset")
    async def demo_ui_reset(
        request: Request,
        x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    ) -> JSONResponse:
        session_id = (x_session_id or "").strip()
        if not session_id:
            return JSONResponse({"ok": False, "error": "Missing X-Session-Id header"}, status_code=400)
        agent = _demo_agents.get((session_id, _mcp_public_base(request)))
        if agent:
            agent.reset_memory()
        return JSONResponse({"ok": True})

    async def _build_openai_tool_list_demo() -> dict[str, Any]:
        tools = await demo_mcp.list_tools()
        openai_tools: list[dict[str, Any]] = []
        for t in tools:
            schema = t.inputSchema
            if hasattr(schema, "model_dump"):
                schema = schema.model_dump(mode="json")
            elif schema is None:
                schema = {"type": "object", "properties": {}}
            openai_tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": (t.description or "")[:8000],
                        "parameters": schema,
                    },
                }
            )
        return {"tools": openai_tools}

    async def _invoke_demo_tool_by_name(tool_name: str, body: dict[str, Any]) -> JSONResponse:
        try:
            raw = await demo_mcp._tool_manager.call_tool(
                tool_name,
                body,
                context=None,
                convert_result=True,
            )
            payload = _prefer_structured_result(_serialize_tool_result(raw))
            return JSONResponse({"ok": True, "result": payload})
        except ToolError as e:
            return JSONResponse({"ok": False, "error": str(e), "tool": tool_name}, status_code=404)
        except Exception as e:
            logger.exception("demo tool %s failed", tool_name)
            return JSONResponse({"ok": False, "error": str(e), "tool": tool_name}, status_code=500)

    @app.get("/demo/tools")
    async def list_demo_tools_for_llm() -> dict[str, Any]:
        return await _build_openai_tool_list_demo()

    @app.post("/demo/tools/{tool_name}")
    async def invoke_demo_tool_http(
        tool_name: str,
        body: dict[str, Any] = Body(default_factory=dict),
    ) -> JSONResponse:
        return await _invoke_demo_tool_by_name(tool_name, body)

    app.mount("/demo/mcp", demo_mcp.streamable_http_app())

    # -----------------------
    # Demo admin REST (read-only)
    # -----------------------
    demo_admin = APIRouter(prefix="/demo/api/admin", tags=["demo-admin"])

    @demo_admin.get("/users")
    async def demo_admin_users() -> dict[str, Any]:
        try:
            with db_conn() as conn:
                rows = query_all(conn, "SELECT id, name, email FROM users ORDER BY id DESC LIMIT 10")
            return {"ok": True, "data": [dict(r) for r in rows]}
        except Exception as e:
            logger.exception("demo_admin_users failed")
            return {"ok": False, "error": str(e)}

    @demo_admin.get("/employees")
    async def demo_admin_employees() -> dict[str, Any]:
        try:
            with db_conn() as conn:
                rows = query_all(conn, "SELECT id, name, title, email, department FROM employees ORDER BY id DESC LIMIT 10")
            return {"ok": True, "data": [dict(r) for r in rows]}
        except Exception as e:
            logger.exception("demo_admin_employees failed")
            return {"ok": False, "error": str(e)}

    @demo_admin.get("/tasks")
    async def demo_admin_tasks() -> dict[str, Any]:
        try:
            with db_conn() as conn:
                rows = query_all(conn, "SELECT id, title, employee_id FROM tasks ORDER BY id DESC LIMIT 10")
                emp_ids = sorted({int(r["employee_id"]) for r in rows if r["employee_id"] is not None})
                emp_map: dict[int, str] = {}
                if emp_ids:
                    placeholders = ",".join(["?"] * len(emp_ids))
                    emp_rows = query_all(conn, f"SELECT id, name FROM employees WHERE id IN ({placeholders})", emp_ids)
                    emp_map = {int(er["id"]): str(er["name"]) for er in emp_rows}
            out = []
            for r in rows:
                d = dict(r)
                eid = d.get("employee_id")
                if eid is not None:
                    try:
                        d["employee_name"] = emp_map.get(int(eid))
                    except Exception:
                        d["employee_name"] = None
                else:
                    d["employee_name"] = None
                out.append(d)
            return {"ok": True, "data": out}
        except Exception as e:
            logger.exception("demo_admin_tasks failed")
            return {"ok": False, "error": str(e)}

    app.include_router(demo_admin)

    # In-memory session store (simple, fast). For multi-instance deployment,
    # replace with Redis keyed by session id.
    # Key (session_id, mcp_base): mcp_base must match this server's port (see _mcp_public_base).
    _agents: dict[tuple[str, str], AIAgent] = {}

    async def _get_agent(session_id: str, mcp_base: str) -> AIAgent:
        key = (session_id, mcp_base)
        agent = _agents.get(key)
        if agent is None:
            agent = AIAgent(mcp_base_url=mcp_base)
            await agent.setup()
            _agents[key] = agent
        return agent

    @app.post("/api/chat")
    async def ui_chat(
        request: Request,
        body: dict[str, Any] = Body(default_factory=dict),
        x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    ) -> JSONResponse:
        """
        UI chat endpoint (session memory per X-Session-Id).
        """
        session_id = (x_session_id or "").strip()
        if not session_id:
            return JSONResponse({"ok": False, "error": "Missing X-Session-Id header"}, status_code=400)
        msg = str(body.get("message") or "").strip()
        if not msg:
            return JSONResponse({"ok": False, "error": "Missing message"}, status_code=400)

        try:
            agent = await _get_agent(session_id, _mcp_public_base(request))
            reply = await agent.chat(msg)
            return JSONResponse({"ok": True, "reply": reply})
        except Exception as e:
            logger.exception("ui chat failed")
            return JSONResponse({"ok": False, "error": str(e)}, status_code=500)

    @app.post("/api/reset")
    async def ui_reset(
        request: Request,
        x_session_id: str | None = Header(default=None, alias="X-Session-Id"),
    ) -> JSONResponse:
        session_id = (x_session_id or "").strip()
        if not session_id:
            return JSONResponse({"ok": False, "error": "Missing X-Session-Id header"}, status_code=400)
        agent = _agents.get((session_id, _mcp_public_base(request)))
        if agent:
            agent.reset_memory()
        return JSONResponse({"ok": True})

    async def _build_openai_tool_list() -> dict[str, Any]:
        tools = await mcp.list_tools()
        openai_tools: list[dict[str, Any]] = []
        for t in tools:
            schema = t.inputSchema
            if hasattr(schema, "model_dump"):
                schema = schema.model_dump(mode="json")
            elif schema is None:
                schema = {"type": "object", "properties": {}}
            openai_tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": (t.description or "")[:8000],
                        "parameters": schema,
                    },
                }
            )
        return {"tools": openai_tools}

    async def _invoke_tool_by_name(
        tool_name: str,
        body: dict[str, Any],
    ) -> JSONResponse:
        try:
            raw = await mcp._tool_manager.call_tool(
                tool_name,
                body,
                context=None,
                convert_result=True,
            )
            payload = _prefer_structured_result(_serialize_tool_result(raw))
            return JSONResponse({"ok": True, "result": payload})
        except ToolError as e:
            return JSONResponse(
                {"ok": False, "error": str(e), "tool": tool_name},
                status_code=404,
            )
        except Exception as e:
            logger.exception("tool %s failed", tool_name)
            return JSONResponse(
                {"ok": False, "error": str(e), "tool": tool_name},
                status_code=500,
            )

    @app.get("/tools")
    async def list_tools_for_llm() -> dict[str, Any]:
        """Expose all registered MCP tools as OpenAI Chat Completions `tools` entries."""
        return await _build_openai_tool_list()

    # Alias: some stacks already use `/tools` for something else on :8000 — use this path.
    @app.get("/api/mcp/tools")
    async def list_tools_alias() -> dict[str, Any]:
        return await _build_openai_tool_list()

    @app.post("/tools/{tool_name}")
    async def invoke_tool_http(
        tool_name: str,
        body: dict[str, Any] = Body(default_factory=dict),
    ) -> JSONResponse:
        """
        Run a tool by name. Body is the JSON argument object (same keys as the
        tool schema). Uses `call_tool` without a live MCP session context.
        """
        return await _invoke_tool_by_name(tool_name, body)

    @app.post("/api/mcp/tools/{tool_name}")
    async def invoke_tool_http_alias(
        tool_name: str,
        body: dict[str, Any] = Body(default_factory=dict),
    ) -> JSONResponse:
        return await _invoke_tool_by_name(tool_name, body)

    app.mount("/mcp", mcp.streamable_http_app())
    return app


def main() -> None:
    # Epilog: copy-paste safe — trailing `python ... # comment` breaks in zsh when
    # interactivecomments is off (`#` is not a comment, so argparse sees `#`, etc.).
    parser = argparse.ArgumentParser(
        description="MazelTov MCP server",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples (run each line as-is; do not put # comments on the same line in zsh):\n"
            "  python main.py\n"
            "  python main.py --mode http --host 127.0.0.1 --port 8000\n"
            "HTTP mode serves MCP Streamable HTTP under the mounted path /mcp"
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("stdio", "http"),
        default="stdio",
        help="stdio for MCP clients; http serves Streamable HTTP under /mcp",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.mode == "stdio":
        logger.info("Starting MCP (stdio transport)")
        mcp.run(transport="stdio")
    else:
        logger.info("Starting MCP (streamable-http on port %s)", args.port)
        logger.info(
            "LLM agent tool HTTP API: GET http://%s:%s/tools (see also /api/mcp/tools)",
            args.host if args.host not in ("0.0.0.0", "::") else "127.0.0.1",
            args.port,
        )
        try:
            uvicorn.run(
                create_http_app(),
                host=args.host,
                port=args.port,
                log_level="info",
            )
        except OSError as e:
            if e.errno in (errno.EADDRINUSE, getattr(errno, "WSAEADDRINUSE", -1)):
                logger.error(
                    "Port %s is already in use. Stop the other process or pick another port, e.g.\n"
                    "  python main.py --mode http --host 127.0.0.1 --port 8765\n"
                    "Then: export MCP_HTTP_BASE=http://127.0.0.1:8765\n"
                    "On macOS, see what holds the port: lsof -nP -iTCP:%s -sTCP:LISTEN",
                    args.port,
                    args.port,
                )
            raise


if __name__ == "__main__":
    main()
