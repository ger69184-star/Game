"""Запись действий человека с F9 (V2.1): logs/human/<date>.jsonl.

Формат записи: (ts, action_type, x, y, duration) — ровно то, что нужно
learning/bc.py как разметка «что человек сделал в этом состоянии».

Запись с экрана (pynput) доступна на Windows-хосте; в песочнице Linux —
только append-функция (пин pynput выставлен win32, см. pyproject).
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

DEFAULT_HUMAN_DIR = Path("logs/human")
_ACTION_TYPES = ("click", "long_press", "swipe", "back", "key")


def record_human_input(
    action_type: str,
    x: int,
    y: int,
    duration: float = 0.0,
    *,
    directory: Path | str = DEFAULT_HUMAN_DIR,
    now: float | None = None,
) -> Path:
    """Дописать одно действие человека в файл дня; возвращает путь файла."""
    if action_type not in _ACTION_TYPES:
        raise ValueError(f"неизвестный action_type: {action_type!r}")
    if duration < 0:
        raise ValueError("duration не может быть отрицательной")
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    day = datetime.fromtimestamp(now if now is not None else time.time()).strftime("%Y-%m-%d")
    path = directory / f"{day}.jsonl"
    record = {
        "ts": now if now is not None else time.time(),
        "action_type": action_type,
        "x": int(x),
        "y": int(y),
        "duration": float(duration),
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def load_human_log(path: Path | str) -> list[dict[str, object]]:
    """Прочитать журнал дня (для калибровки humanizer и анализа)."""
    records: list[dict[str, object]] = []
    file_path = Path(path)
    if not file_path.is_file():
        return records
    for line in file_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def start_listener(directory: Path | str = DEFAULT_HUMAN_DIR) -> object:
    """Запустить pynput-слушатель F9 (Windows/macOS); возвращает Listener.

    TODO(unknown): полный маппинг жестов (свайп = два клика, back = кнопка
    "Назад") проверить на реальном Android-хосте — в песочнице нет pynput.
    """
    from pynput import mouse  # noqa: PLC0415 — импорт по требованию платформы

    presses: dict[object, float] = {}

    def on_click(x: float, y: float, button: object, pressed: bool) -> None:
        if pressed:
            presses[button] = time.time()
            return
        started = presses.pop(button, None)
        duration = 0.0 if started is None else time.time() - started
        action_type = "long_press" if duration >= 0.5 else "click"
        record_human_input(action_type, int(x), int(y), duration, directory=directory)

    listener = mouse.Listener(on_click=on_click)
    listener.start()
    return listener
