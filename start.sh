#!/usr/bin/env bash
# Thin wrapper around start.py — run from repo root.
# Prefers the root .venv created by ./install.sh.
set -euo pipefail
cd "$(dirname "$0")"

if [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python start.py "$@"
fi

exec python3 start.py "$@"
