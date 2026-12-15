#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 was not found. Install Python 3, then run this file again." >&2
  exit 1
fi

exec python3 "$SCRIPT_DIR/run_game.py" "$@"
