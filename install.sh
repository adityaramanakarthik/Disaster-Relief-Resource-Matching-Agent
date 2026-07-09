#!/usr/bin/env bash
# Create .venv and install all unified DRA_1 + DRA_2 dependencies.
# Prefers Python 3.10+ (required by CrewAI / DRA_1).
set -euo pipefail
cd "$(dirname "$0")"

pick_python() {
  local c
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1; then
      if "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
        echo "$c"
        return 0
      fi
    fi
  done
  return 1
}

PY="$(pick_python || true)"
if [[ -z "${PY}" ]]; then
  echo "Python 3.10+ is required. Install it and re-run ./install.sh" >&2
  exit 1
fi

exec "$PY" install.py "$@"
