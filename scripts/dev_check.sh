#!/usr/bin/env bash
# Локальный прогон ровно тех проверок, что и в CI (без эмулятора).
set -euo pipefail
cd "$(dirname "$0")/.."

uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest -m "not emu"
