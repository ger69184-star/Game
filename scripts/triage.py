#!/usr/bin/env python3
"""Триаж инцидентов из лога → категория, стабильный id, заготовка репро (V2.3).

Правило ТЗ: фикс без репро (`scripts/repro/<id>.py`) не принимается;
без регрессионного теста баг не закрывается.

    python -m scripts.triage --log logs/gameagent.log
    python -m scripts.triage --log logs/gameagent.log --write-repro

Категории: perception / control / planner / learning — по именам событий
и полей structlog-лога (level >= warning).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

# Порядок важен: более специфичные подстроки раньше.
_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("control", ("adb", "bad_action", "out_of_bounds", "keycode", "action_invalid", "input")),
    ("perception", ("capture", "ocr", "detect", "classif")),
    (
        "planner",
        ("no_policy", "step_timeout", "self_healing", "stall", "reward", "no_ad", "step_error"),
    ),
    ("learning", ("trajectory", "storage", "parquet", "save_failed", "dataset", "archive")),
)
_LEVELS = ("warning", "error", "critical")
_NOISE = re.compile(r"\d+")
_REPRO_DIR = Path("scripts/repro")


@dataclass(frozen=True, slots=True)
class Incident:
    """Одна подпись инцидента: категория + событие + сообщение."""

    id: str
    category: str
    event: str
    message: str
    count: int
    sample: dict[str, object]


def classify(event: str, message: str = "") -> str:
    """Категория по имени события и сообщению (иначе 'other')."""
    haystack = f"{event} {message}".lower()
    for category, needles in _CATEGORIES:
        if any(needle in haystack for needle in needles):
            return category
    return "other"


def _normalize(message: str) -> str:
    """Убрать цифры/uuid, чтобы подпись была стабильной между запусками."""
    return _NOISE.sub("#", message.lower()).strip()[:120]


def signature_id(category: str, event: str, message: str) -> str:
    payload = f"{category}:{event}:{_normalize(message)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


def _extract_message(record: dict[str, object]) -> str:
    parts: list[str] = []
    for key in ("reason", "outcome", "error", "message", "state"):
        value = record.get(key)
        if isinstance(value, str) and value:
            parts.append(value)
    return " ".join(parts)


def triage(log_path: Path | str) -> list[Incident]:
    """Собрать инциденты (level>=warning) из structlog-JSONL; по count ↓."""
    path = Path(log_path)
    if not path.is_file():
        raise FileNotFoundError(f"лог не найден: {path}")
    counts: Counter[str] = Counter()
    samples: dict[str, dict[str, object]] = {}
    meta: dict[str, tuple[str, str, str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        level = str(record.get("level", "")).lower()
        if level not in _LEVELS:
            continue
        event = str(record.get("event", "unknown"))
        message = _extract_message(record)
        category = classify(event, message)
        incident_id = signature_id(category, event, message)
        counts[incident_id] += 1
        meta.setdefault(incident_id, (category, event, message))
        samples.setdefault(incident_id, record)
    return [
        Incident(
            id=incident_id,
            category=category,
            event=event,
            message=message,
            count=counts[incident_id],
            sample=samples[incident_id],
        )
        for incident_id, (category, event, message) in sorted(
            meta.items(), key=lambda item: (-counts[item[0]], item[0])
        )
    ]


_REPRO_TEMPLATE = '''#!/usr/bin/env python3
"""Репро инцидента {id}: {event} (категория {category}).

Порядок по ТЗ V2.3:
  1. Этот скрипт воспроизводит ошибку (до фикса — падает, код возврата 1);
  2. Фикс без запущенного репро не принимается;
  3. Баг закрывается только вместе с регрессионным тестом.

Исходная строка лога (контекст):
{sample}

TODO(unknown): подставить реальный сценарий — для control-ошибок повторить
действие через gameagent.control.input.execute_action с FakeAdb/device.py;
для perception — снять кадр (--dump) и прогнать классификатор; для planner —
воспроизвести политику на фейковых состояниях (см. tests/test_fsm.py).
"""

from __future__ import annotations

import json
import sys

LOG_LINE = json.loads(r\'\'\'{sample_json}\'\'\')


def main() -> int:
    event = LOG_LINE.get("event", "?")
    print(f"репро {id}: событие={{event!r}} — сценарий TODO(unknown)")
    return 1  # не воспроизведено: репро обязано падать ДО фикса


if __name__ == "__main__":
    raise SystemExit(main())
'''


def write_repro(incident: Incident, directory: Path | str = _REPRO_DIR) -> Path:
    """Создать заготовку scripts/repro/<id>.py (идемпотентно)."""
    target = Path(directory) / f"{incident.id}.py"
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    sample_json = json.dumps(incident.sample, ensure_ascii=False)
    content = _REPRO_TEMPLATE.format(
        id=incident.id,
        event=incident.event,
        category=incident.category,
        sample=sample_json,
        sample_json=sample_json,
    )
    target.write_text(content, encoding="utf-8")
    target.chmod(0o755)
    return target


def render_table(incidents: list[Incident]) -> str:
    lines = [
        "| id | категория | событие | count | репро |",
        "|---|---|---|---:|---|",
    ]
    for incident in incidents:
        repro = f"`scripts/repro/{incident.id}.py`"
        lines.append(
            f"| {incident.id} | {incident.category} | {incident.event} "
            f"| {incident.count} | {repro} |"
        )
    if not incidents:
        lines.append("| — | — | инцидентов level>=warning нет | 0 | — |")
    return "\\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Триаж лога агента (V2.3)")
    parser.add_argument("--log", type=Path, default=Path("logs/gameagent.log"))
    parser.add_argument(
        "--write-repro",
        action="store_true",
        help="создать scripts/repro/<id>.py для каждого инцидента",
    )
    args = parser.parse_args(argv)
    try:
        incidents = triage(args.log)
    except FileNotFoundError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(render_table(incidents))
    if args.write_repro:
        for incident in incidents:
            path = write_repro(incident)
            print(f"репро: {path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
