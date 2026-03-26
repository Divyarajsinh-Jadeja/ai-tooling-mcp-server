#!/usr/bin/env python3
"""
Serve only the web UI (static files under `ui/`) on its own port.

Use when the API already runs elsewhere, e.g.:

  Terminal 1: python main.py --mode http --host 127.0.0.1 --port 8765
  Terminal 2: python serve_ui.py --port 5175

Then open http://127.0.0.1:5175/ — the page calls the API at http://127.0.0.1:8765
(override with ?api=http://127.0.0.1:PORT if your backend port differs).
"""

from __future__ import annotations

import argparse
import functools
import http.server
import socketserver
import webbrowser
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Static Chat UI server (separate from main.py API port)")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5175, help="Port for the UI only (default 5175)")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the browser automatically",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent / "ui"
    if not root.is_dir():
        raise SystemExit(f"Missing ui directory: {root}")

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))

    class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True

    with ThreadingHTTPServer((args.host, args.port), handler) as httpd:
        url = f"http://{args.host}:{args.port}/"
        print(f"Serving UI from {root}")
        print(f"  → Open {url}")
        print("  (API should be on e.g. http://127.0.0.1:8765 — set ?api=... if different)")
        if not args.no_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
