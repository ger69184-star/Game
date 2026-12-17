#!/usr/bin/env bash
# Локальный прогон ровно тех проверок, что и в CI (без эмулятора).
set -euo pipefail
cd "$(dirname "$0")/.."

# Тяжёлые extras (train/paddle) — только здесь; без них на телефоне (Termux).
uv sync --locked --all-groups --all-extras
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy src tests
uv run --no-sync pytest -m "not emu"
