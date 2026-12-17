"""Приоритетный буфер опыта: застрявшее всплывает наверх (V2.1).

Формула приоритета (полная — в docs/algorithms/replay.md):

    P = (steps - stalls)^1 / (stalls + 1) * sqrt(stalls)

Смысл: много шагов без застреваний → большой базис; застревания дают
квадратный рост (чем больше завис, тем больше нужен повтор). Сложение —
неизменяемый переполняемый кольцевой буфер по приоритету.
"""

from __future__ import annotations

import heapq
import math
from typing import TypeVar

from gameagent.models import Trajectory

_T = TypeVar("_T")


def priority(*, steps: int, stalls: int) -> float:
    """Приоритет траектории (см. docs/algorithms/replay.md)."""
    if steps <= 0 or stalls <= 0:
        return 0.0
    return float(math.sqrt(stalls) * math.log1p(steps))


class ReplayBuffer:
    """Переполняемый буфер: pop по приоритету, при переполнении — минимум."""

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity должен быть > 0")
        self._capacity = capacity
        # min-heap по приоритету: heapq[0] — наименьший.
        self._heap: list[tuple[float, int, Trajectory]] = []
        self._counter = 0

    def __len__(self) -> int:
        return len(self._heap)

    @property
    def capacity(self) -> int:
        return self._capacity

    def push(self, trajectory: Trajectory, *, stalls: int | None = None) -> None:
        """Добавить траекторию; при переполнении вытесняется худшая."""
        stall_count = stalls if stalls is not None else _count_stalls(trajectory)
        prio = priority(steps=len(trajectory.steps), stalls=stall_count)
        entry = (prio, self._counter, trajectory)
        self._counter += 1
        if len(self._heap) < self._capacity:
            heapq.heappush(self._heap, entry)
        elif prio > self._heap[0][0]:
            heapq.heapreplace(self._heap, entry)

    def pop(self) -> Trajectory | None:
        """Достать траекторию с наибольшим приоритетом."""
        if not self._heap:
            return None
        best = max(self._heap, key=lambda entry: (entry[0], entry[1]))
        self._heap.remove(best)
        heapq.heapify(self._heap)
        return best[2]

    def sample(self, n: int) -> list[Trajectory]:
        """Топ-n по приоритету (без вынимания из буфера)."""
        ordered = sorted(self._heap, key=lambda entry: (entry[0], entry[1]), reverse=True)
        return [entry[2] for entry in ordered[:n]]


def _count_stalls(trajectory: Trajectory) -> int:
    return sum(1 for step in trajectory.steps if step.outcome in {"stalled", "wait"})
