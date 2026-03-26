"""
Interactive CLI for the OpenRouter-powered agent.

Prerequisites:
  1. Start the MCP HTTP server (exposes GET /tools and POST /tools/{name}):
       python main.py --mode http --host 127.0.0.1 --port 8000
  2. Export OPENROUTER_API_KEY (and optional OPENROUTER_HTTP_REFERER, OPENROUTER_APP_TITLE).

Environment:
  MCP_HTTP_BASE       — default http://127.0.0.1:8000
  OPENROUTER_API_KEY  — required
  OPENROUTER_MODEL    — optional override (default openai/gpt-4o-mini)
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from ai_agent import AIAgent

# Load `.env` from the project directory (folder containing `run.py`), not only CWD.
_PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(_PROJECT_ROOT / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run")


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Chat with the MCP-backed OpenRouter agent")
    p.add_argument(
        "--mcp-base",
        default=os.environ.get("MCP_HTTP_BASE", "http://127.0.0.1:8000"),
        help="MCP HTTP base URL (GET /tools, POST /tools/{tool_name})",
    )
    p.add_argument(
        "--model",
        default=os.environ.get("OPENROUTER_MODEL", ""),
        help="OpenRouter model id (default: openai/gpt-4o-mini via env)",
    )
    return p.parse_args()


async def _async_main() -> int:
    args = _parse_args()
    model = args.model.strip() or None

    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key or "..." in key:
        logger.error(
            "OPENROUTER_API_KEY is missing. Add it to %s or run:\n"
            "  export OPENROUTER_API_KEY='sk-or-v1-...'\n"
            "Create a key at: https://openrouter.ai/keys",
            _PROJECT_ROOT / ".env",
        )
        return 1

    try:
        agent = AIAgent(mcp_base_url=args.mcp_base, model=model)
        await agent.setup()
    except Exception as e:
        logger.error("%s", e)
        return 1

    print("Agent ready. Type 'exit' or 'quit' to stop, 'reset' to clear history.\n")

    while True:
        try:
            line = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not line:
            continue
        low = line.lower()
        if low in ("exit", "quit", "q"):
            break
        if low == "reset":
            agent.reset_memory()
            print("(history cleared)\n")
            continue

        reply = await agent.chat(line)
        print(f"Assistant: {reply}\n")

    return 0


def main() -> None:
    try:
        raise SystemExit(asyncio.run(_async_main()))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
