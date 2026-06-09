#!/usr/bin/env bash
# VS Code Foundry installer — POSIX wrapper around install-foundry.py.
# Forwards all arguments to the Python implementation.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY_INSTALLER="${SCRIPT_DIR}/install-foundry.py"

if [[ ! -f "$PY_INSTALLER" ]]; then
  echo "ERROR: install-foundry.py not found at $PY_INSTALLER" >&2
  exit 2
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 is required. Install Python 3.10+ and retry." >&2
  exit 2
fi

exec python3 "$PY_INSTALLER" "$@"
