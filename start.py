#!/usr/bin/env python3
"""Launch landing page + Streamlit + Flask on three ports.

  http://localhost:8080  landing
  http://localhost:8501  Individuals (Streamlit)
  http://localhost:5050  Organizations (Flask)

Usage:
    ./start.sh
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
VENV_PYTHON = (
    ROOT / ".venv" / "Scripts" / "python.exe"
    if sys.platform == "win32"
    else ROOT / ".venv" / "bin" / "python"
)

LANDING_PORT = 8080
STREAMLIT_PORT = 8501
FLASK_PORT = 5050

processes: list[subprocess.Popen] = []


def resolve_python() -> str:
    if VENV_PYTHON.is_file():
        return str(VENV_PYTHON)
    return sys.executable


def ensure_venv_runtime() -> None:
    if not VENV_PYTHON.is_file():
        print(
            "ERROR: .venv not found. Run ./install.sh first, then ./start.sh",
            file=sys.stderr,
        )
        sys.exit(1)
    venv_py = str(VENV_PYTHON.resolve())
    current = str(Path(sys.executable).resolve())
    if current != venv_py:
        os.execv(venv_py, [venv_py, str(Path(__file__).resolve()), *sys.argv[1:]])


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(LANDING_DIR), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        pass


def start_landing() -> socketserver.TCPServer:
    if not (LANDING_DIR / "index.html").is_file():
        print(f"ERROR: missing {LANDING_DIR / 'index.html'}", file=sys.stderr)
        sys.exit(1)
    socketserver.TCPServer.allow_reuse_address = True
    server = socketserver.TCPServer(("0.0.0.0", LANDING_PORT), QuietHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def start_streamlit(python_exe: str) -> subprocess.Popen:
    app = DRA1 / "app.py"
    if not app.is_file():
        print(f"ERROR: missing {app}", file=sys.stderr)
        sys.exit(1)
    return subprocess.Popen(
        [
            python_exe, "-m", "streamlit", "run", str(app),
            "--server.port", str(STREAMLIT_PORT),
            "--server.headless", "true",
            "--browser.gatherUsageStats", "false",
        ],
        cwd=str(DRA1),
        env={**os.environ},
    )


def start_flask(python_exe: str) -> subprocess.Popen:
    app = DRA2 / "app.py"
    if not app.is_file():
        print(f"ERROR: missing {app}", file=sys.stderr)
        sys.exit(1)
    return subprocess.Popen(
        [python_exe, str(app)],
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
    ensure_venv_runtime()
    python_exe = resolve_python()

    print("=" * 56)
    print("  ReliefMatch")
    print("=" * 56)
    print(f"Python: {python_exe}")
    print("Starting…")

    server = start_landing()
    print(f"  Landing         http://localhost:{LANDING_PORT}")
    try:
        processes.append(start_streamlit(python_exe))
        print(f"  Individuals     http://localhost:{STREAMLIT_PORT}")
        processes.append(start_flask(python_exe))
        print(f"  Organizations   http://localhost:{FLASK_PORT}")
    except Exception:
        shutdown(server)
        raise

    print()
    print("Open http://localhost:8080 — links go to the other apps.")
    print("Ctrl+C to stop.")
    print()

    def _handle(signum, frame):  # noqa: ARG001
        shutdown(server)
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)

    try:
        while True:
            for proc in processes:
                code = proc.poll()
                if code is not None:
                    print(f"\nA child exited (code {code}). Stopping.")
                    shutdown(server)
                    sys.exit(code or 1)
            time.sleep(0.5)
    except KeyboardInterrupt:
        shutdown(server)


if __name__ == "__main__":
    main()
