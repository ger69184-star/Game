"""learning — сбор траекторий, self-critique, хранение опыта по игре.

M2: JSONL-лог траекторий (logs/trajectories/*.jsonl).
M3: self-critique после сессии (docs/reports/).
M4: индексация опыта, imitation learning, сравнение success rate «до/после».
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from gameagent.models import StepRecord, Trajectory

__all__ = [
    "CritiqueReport",
    "ExperienceIndex",
    "SelfCritic",
    "TrajectoryStore",
]


@runtime_checkable
class TrajectoryStore(Protocol):
    """Хранилище траекторий (реализация M2: JSONL в logs/trajectories/)."""

    def save(self, trajectory: Trajectory) -> None: ...

    def list(self, *, game_id: str | None = None, limit: int = 100) -> Sequence[Trajectory]: ...


@runtime_checkable
class ExperienceIndex(Protocol):
    """Индекс опыта по (игра, состояние) — M4, для imitation learning."""

    def similar_steps(self, game_id: str, state: str, *, k: int = 5) -> Sequence[StepRecord]: ...


@dataclass(frozen=True, slots=True)
class CritiqueReport:
    """Разбор сессии после прогона (M3, сохраняется в docs/reports/)."""

    summary: str
    failure_states: tuple[str, ...] = ()
    suggestions: tuple[str, ...] = ()


@runtime_checkable
class SelfCritic(Protocol):
    """Self-critique: траектория → отчёт о проблемах и советах."""

    def critique(self, trajectory: Trajectory) -> CritiqueReport: ...
