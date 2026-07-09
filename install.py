#!/usr/bin/env python3
"""Create a root virtualenv and install all unified dependencies.

Requires Python 3.10+ (CrewAI / DRA_1). Prefer launching with a 3.10+
interpreter, e.g.:

    python3.12 install.py
    ./install.sh

Options:
    python install.py --recreate   # delete .venv and reinstall
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
ENV_EXAMPLE = ROOT / "DRA_2" / ".env.example"
ENV_FILE = ROOT / "DRA_2" / ".env"
MIN_PY = (3, 10)


def venv_python() -> Path:
    if sys.platform == "win32":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def activate_hint() -> str:
    if sys.platform == "win32":
        return r".venv\Scripts\activate"
    return "source .venv/bin/activate"


def run(cmd: list[str], **kwargs) -> None:
    print(f"\n→ {' '.join(cmd)}")
    subprocess.check_call(cmd, **kwargs)


def find_python_310_plus() -> str:
    """Return a Python 3.10+ executable path, preferring the current interpreter."""
    candidates: list[str] = []
    if sys.version_info >= MIN_PY:
        candidates.append(sys.executable)

    names = [
        "python3.13",
        "python3.12",
        "python3.11",
        "python3.10",
        "python3",
        "python",
    ]
    for name in names:
        path = shutil.which(name)
        if path and path not in candidates:
            candidates.append(path)

    for path in candidates:
        try:
            out = subprocess.check_output(
                [path, "-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"],
                text=True,
            ).strip()
            major, minor = (int(x) for x in out.split(".", 1))
            if (major, minor) >= MIN_PY:
                return path
        except (subprocess.CalledProcessError, ValueError, OSError):
            continue

    raise SystemExit(
        "Python 3.10+ is required (CrewAI / DRA_1).\n"
        "Install Python 3.10+ and re-run, e.g.:\n"
        "  python3.12 install.py\n"
        "  ./install.sh"
    )


def ensure_venv(recreate: bool, python_exe: str) -> None:
    if recreate and VENV_DIR.exists():
        print(f"Removing existing venv at {VENV_DIR}")
        shutil.rmtree(VENV_DIR)

    if VENV_DIR.exists():
        # Verify existing venv meets the version floor
        try:
            out = subprocess.check_output(
                [str(venv_python()), "-c",
                 "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"],
                text=True,
            ).strip()
            major, minor = (int(x) for x in out.split(".", 1))
            if (major, minor) < MIN_PY:
                print(
                    f"Existing .venv is Python {out} (< 3.10). Recreating with {python_exe}"
                )
                shutil.rmtree(VENV_DIR)
            else:
                print(f"Using existing virtual environment at {VENV_DIR} (Python {out})")
                return
        except (subprocess.CalledProcessError, ValueError, OSError, FileNotFoundError):
            print("Existing .venv looks broken; recreating")
            shutil.rmtree(VENV_DIR)

    print(f"Creating virtual environment at {VENV_DIR}")
    print(f"  interpreter: {python_exe}")
    # Use the chosen interpreter's venv module so the env matches that version
    run([python_exe, "-m", "venv", str(VENV_DIR)])


def install_requirements() -> None:
    if not REQUIREMENTS.is_file():
        raise SystemExit(f"Missing {REQUIREMENTS}")

    py = str(venv_python())
    run([py, "-m", "pip", "install", "--upgrade", "pip"])
    # Prefer wheels so packages like cryptography do not need a local Rust toolchain.
    run([py, "-m", "pip", "install", "--prefer-binary", "-r", str(REQUIREMENTS)])


def ensure_env_file() -> None:
    if ENV_FILE.exists():
        print(f"Found {ENV_FILE.relative_to(ROOT)}")
        return
    if ENV_EXAMPLE.is_file():
        shutil.copy(ENV_EXAMPLE, ENV_FILE)
        print(f"Created {ENV_FILE.relative_to(ROOT)} from .env.example")
    else:
        print("No DRA_2/.env.example found; skipping .env setup")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Install ReliefMatch (DRA_1 + DRA_2) dependencies"
    )
    parser.add_argument(
        "--recreate",
        action="store_true",
        help="Delete .venv and create a fresh environment before installing",
    )
    args = parser.parse_args()

    os.chdir(ROOT)
    print("=" * 56)
    print("  ReliefMatch — install")
    print("=" * 56)
    print(f"Root: {ROOT}")
    print(f"Requirements: {REQUIREMENTS.name}")

    python_exe = find_python_310_plus()
    print(f"Python: {python_exe}")

    ensure_venv(recreate=args.recreate, python_exe=python_exe)
    install_requirements()
    ensure_env_file()

    print()
    print("=" * 56)
    print("  Install complete")
    print("=" * 56)
    print()
    print("Next steps:")
    print(f"  1. Activate the venv:  {activate_hint()}")
    print("  2. Start Ollama (e.g. ollama serve)")
    print("  3. Launch the suite:   python start.py")
    print()
    print("Apps after launch:")
    print("  Landing        http://localhost:8080")
    print("  Individuals    http://localhost:8501")
    print("  Organizations  http://localhost:5000")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        print(f"\nInstall failed (exit {exc.returncode}).", file=sys.stderr)
        sys.exit(exc.returncode)
