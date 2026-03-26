#!/usr/bin/env python3
"""
Run the MCP HTTP server and (optionally) the static UI in **one terminal**.

- Easiest: only `main.py` — open http://127.0.0.1:PORT/ui/ (no second terminal).
- `python run_dev.py` also starts `serve_ui.py` on another port if you prefer that.

Examples:
  python run_dev.py --api-only
  python run_dev.py
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _wait_health(url: str, timeout: float = 45.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url} — is the server starting correctly?")


def main() -> int:
    p = argparse.ArgumentParser(description="One-terminal dev: main.py + optional serve_ui.py")
    p.add_argument(
        "--api-only",
        action="store_true",
        help="Only run main.py (built-in UI at http://127.0.0.1:PORT/ui/)",
    )
    p.add_argument("--host", default="127.0.0.1", help="Bind host for main.py")
    p.add_argument("--mcp-port", type=int, default=int(os.environ.get("MCP_DEV_PORT", "8765")))
    p.add_argument("--ui-port", type=int, default=int(os.environ.get("UI_DEV_PORT", "5175")))
    args = p.parse_args()

    py = sys.executable
    api = subprocess.Popen(
        [py, str(ROOT / "main.py"), "--mode", "http", "--host", args.host, "--port", str(args.mcp_port)],
        cwd=str(ROOT),
    )
    children: list[subprocess.Popen] = [api]

    def stop_children() -> None:
        for c in reversed(children):
            if c.poll() is None:
                c.terminate()
        for c in reversed(children):
            try:
                c.wait(timeout=5)
            except subprocess.TimeoutExpired:
                c.kill()

    def _on_signal(*_: object) -> None:
        stop_children()
        sys.exit(0)

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    base = f"http://{args.host}:{args.mcp_port}".replace("0.0.0.0", "127.0.0.1")
    try:
        _wait_health(f"{base}/healthz")
        print(f"MCP API: {base}/  (health: {base}/healthz)")
        print(f"Chat UI (same server): {base}/ui/")
        if args.api_only:
            print("Press Ctrl+C to stop.")
            return api.wait()

        ui = subprocess.Popen(
            [py, str(ROOT / "serve_ui.py"), "--host", args.host, "--port", str(args.ui_port), "--no-browser"],
            cwd=str(ROOT),
        )
        children.append(ui)
        time.sleep(0.3)
        ui_url = f"http://{args.host}:{args.ui_port}/".replace("0.0.0.0", "127.0.0.1")
        print(f"Chat UI (extra port): {ui_url}")
        print("Press Ctrl+C to stop both.")
        return api.wait()
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        stop_children()


if __name__ == "__main__":
    raise SystemExit(main())
