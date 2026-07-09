#!/usr/bin/env python3
"""Launch landing page + DRA_1 (Streamlit) + DRA_2 (Flask).

Usage (from repo root, venv activated):
    python start.py
"""
from __future__ import annotations

import http.server
import os
import signal
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LANDING_DIR = ROOT / "landing"
DRA1 = ROOT / "DRA_1"
DRA2 = ROOT / "DRA_2"

LANDING_PORT = 8080
STREAMLIT_PORT = 8501
FLASK_PORT = 5000

processes: list[subprocess.Popen] = []


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(LANDING_DIR), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        # Keep launcher output readable
        pass


def start_landing() -> socketserver.TCPServer:
    if not (LANDING_DIR / "index.html").is_file():
        print(f"ERROR: landing page not found at {LANDING_DIR / 'index.html'}", file=sys.stderr)
        sys.exit(1)

    # Allow quick restart after Ctrl+C
    socketserver.TCPServer.allow_reuse_address = True
    server = socketserver.TCPServer(("0.0.0.0", LANDING_PORT), QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def start_streamlit() -> subprocess.Popen:
    app = DRA1 / "app.py"
    if not app.is_file():
        print(f"ERROR: Streamlit app not found at {app}", file=sys.stderr)
        sys.exit(1)

    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app),
        "--server.port",
        str(STREAMLIT_PORT),
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
    ]
    return subprocess.Popen(
        cmd,
        cwd=str(DRA1),
        env={**os.environ},
    )


def start_flask() -> subprocess.Popen:
    app = DRA2 / "app.py"
    if not app.is_file():
        print(f"ERROR: Flask app not found at {app}", file=sys.stderr)
        sys.exit(1)

    return subprocess.Popen(
        [sys.executable, str(app)],
        cwd=str(DRA2),
        env={**os.environ},
    )


def shutdown(server: socketserver.TCPServer | None = None) -> None:
    print("\nShutting down…")
    for proc in processes:
        if proc.poll() is None:
            proc.terminate()
    deadline = time.time() + 5
    for proc in processes:
        remaining = max(0, deadline - time.time())
        try:
            proc.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            proc.kill()
    if server is not None:
        server.shutdown()
    print("Stopped.")


def main() -> None:
    print("=" * 56)
    print("  ReliefMatch — Disaster Relief Resource-Matching Agent")
    print("=" * 56)
    print()
    print("Starting services…")

    server = start_landing()
    print(f"  [ok] Landing page     → http://localhost:{LANDING_PORT}")

    try:
        processes.append(start_streamlit())
        print(f"  [ok] Individuals      → http://localhost:{STREAMLIT_PORT}")
        processes.append(start_flask())
        print(f"  [ok] Organizations    → http://localhost:{FLASK_PORT}")
    except Exception:
        shutdown(server)
        raise

    print()
    print("Open the landing page and choose your path.")
    print("Press Ctrl+C to stop all services.")
    print()

    def _handle_signal(signum, frame):  # noqa: ARG001
        shutdown(server)
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        while True:
            for proc in processes:
                code = proc.poll()
                if code is not None:
                    print(f"\nA child process exited (code {code}). Stopping the rest.")
                    shutdown(server)
                    sys.exit(code or 1)
            time.sleep(0.5)
    except KeyboardInterrupt:
        shutdown(server)


if __name__ == "__main__":
    main()
