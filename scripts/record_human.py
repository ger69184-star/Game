#!/usr/bin/env python3
"""Запись действий человека для BC/калибровки (V2.1, ТЗ: F9-подтверждения).

Клавиша подтверждения — TODO(unknown): в ТЗ «F9», но реальный маппинг
клавиш/жестов нужно проверить на хосте с установленным pynput (Windows);
в песочнице Linux пин pynput выключен (см. pyproject).

Запуск (на хосте с Android-дисплеем):
    python -m scripts.record_human --out logs/human
Дальше просто играйте; каждое действие пишется в logs/human/<date>.jsonl
строкой (ts, action_type, x, y, duration).
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

# Запуск из корня репо без установки пакета.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gameagent.learning.humanlog import (  # noqa: E402
    DEFAULT_HUMAN_DIR,
    load_human_log,
    start_listener,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Запись действий человека (F9) → JSONL")
    parser.add_argument("--out", type=Path, default=DEFAULT_HUMAN_DIR)
    parser.add_argument(
        "--stats",
        action="store_true",
        help="только показать статистику уже записанного и выйти",
    )
    args = parser.parse_args(argv)

    if args.stats:
        files = sorted(Path(args.out).glob("*.jsonl")) if Path(args.out).is_dir() else []
        total = sum(len(load_human_log(path)) for path in files)
        for path in files:
            print(f"{path.name}: {len(load_human_log(path))} записей")
        print(f"всего: {total} записей в {args.out}")
        return 0

    try:
        listener = start_listener(args.out)
    except ImportError as exc:
        print(
            f"pynput недоступен ({exc}). На Linux-хосте запись через pynput "
            "не поддерживается — TODO(unknown): альтернатива (getevent/adb shell).",
            file=sys.stderr,
        )
        return 2

    print(f"слушатель запущен → {args.out}. Ctrl+C — остановить.")
    try:
        while listener.is_alive():  # type: ignore[attr-defined]
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nостановлено.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
