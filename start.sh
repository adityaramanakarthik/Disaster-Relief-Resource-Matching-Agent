#!/usr/bin/env bash
# Thin wrapper around start.py — run from repo root.
set -euo pipefail
cd "$(dirname "$0")"
exec python3 start.py "$@"
