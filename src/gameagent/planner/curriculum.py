"""Куррикулум агента: простые уровни → сложные, со статистикой успеваемости (V2.1).

Метрика куррикулума (V2): сессии до стабильного успеха по уровням;
цель — минус 30% сессий относительно безкуррикулярного порядка.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class LevelStats:
    """Сколько попыток/успехов уже накоплено на уровне."""

    attempts: int = 0
    successes: int = 0

    @property
    def success_rate(self) -> float:
        return self.successes / self.attempts if self.attempts else 0.0


class Curriculum:
    """Порядок уровней + персистентная статистика (JSON-файл)."""

    def __init__(self, levels: list[str], stats_path: Path | str | None = None) -> None:
        if not levels:
            raise ValueError("список уровней пуст")
        self._levels = list(levels)
        self._stats_path = Path(stats_path) if stats_path else None
        self._stats: dict[str, LevelStats] = {level: LevelStats() for level in levels}
        if self._stats_path and self._stats_path.is_file():
            self._load()

    @property
    def levels(self) -> tuple[str, ...]:
        return tuple(self._levels)

    def ordered(self) -> list[str]:
        """Простые → сложные: сначала освоенные (rate >= 0.5), потом остальные."""
        mastered = [
            level
            for level in self._levels
            if self._stats[level].success_rate >= 0.5 and self._stats[level].attempts > 0
        ]
        rest = [level for level in self._levels if level not in mastered]
        return [*mastered, *rest]

    def next_level(self) -> str | None:
        """Следующий уровень: первый неосвоенный из ordered()."""
        for level in self.ordered():
            if self._stats[level].success_rate < 0.5 or self._stats[level].attempts == 0:
                return level
        return None

    def record(self, level: str, *, success: bool) -> None:
        """Засчитать попытку уровня и сохранить статистику."""
        if level not in self._stats:
            raise KeyError(f"неизвестный уровень: {level}")
        stats = self._stats[level]
        self._stats[level] = LevelStats(
            attempts=stats.attempts + 1,
            successes=stats.successes + (1 if success else 0),
        )
        self._save()

    def stats(self, level: str) -> LevelStats:
        return self._stats[level]

    def _load(self) -> None:
        assert self._stats_path is not None
        payload = json.loads(self._stats_path.read_text(encoding="utf-8"))
        for level, values in payload.items():
            if level in self._stats:
                self._stats[level] = LevelStats(
                    attempts=int(values["attempts"]),
                    successes=int(values["successes"]),
                )

    def _save(self) -> None:
        if self._stats_path is None:
            return
        self._stats_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            level: {"attempts": stats.attempts, "successes": stats.successes}
            for level, stats in self._stats.items()
        }
        self._stats_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
