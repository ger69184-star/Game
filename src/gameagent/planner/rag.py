"""RAG v2: retrieval по похожим траекториям (sqlite-vec) (V2.2).

Эмбеддинг траектории — детерминированный вектор без моделей:
мешок сырых состояний (8 hash-бакетов) + статистика исходов (5 измерений)
= 13 измерений. Индекс — SQLite-таблица `vec0` (расширение sqlite-vec).

Использование: текущий контекст (последовательность состояний/статистика)
→ top-k похожих прошлых сессий → кандидат действий/статистика успеха.
Интеграция с FSM/RAG+LLM (M3) — TODO(unknown): подключить вызов на
неизвестном состоянии, проверить прирост success rate на реальной игре.

Метрика: санити-покрытие — `tests/test_rag.py` (поиск находит саму
траекторию первой, k ограничивает выдачу).
"""

from __future__ import annotations

import hashlib
import math
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import sqlite_vec

from gameagent.models import Trajectory

EMBED_DIM = 13
_STATE_BUCKETS = 8
_DEFAULT_DB = Path("data/registry/trajectories.db")
_STALL_OUTCOMES = frozenset({"stalled", "wait"})


def trajectory_embedding(trajectory: Trajectory) -> list[float]:
    """Детерминированный вектор траектории (см. модульный docstring)."""
    buckets = [0.0] * _STATE_BUCKETS
    for step in trajectory.steps:
        digest = hashlib.sha256(step.state.encode("utf-8")).digest()
        buckets[digest[0] % _STATE_BUCKETS] += 1.0
    n = len(trajectory.steps)
    norm = sum(buckets) or 1.0
    bag = [value / norm for value in buckets]

    stalls = sum(1 for step in trajectory.steps if step.outcome in _STALL_OUTCOMES)
    avg_reward = sum(step.reward for step in trajectory.steps) / max(1, n)
    if trajectory.finished_at is not None:
        duration = max(0.0, trajectory.finished_at - trajectory.started_at)
    else:
        duration = 0.0
    extras = [
        1.0 if trajectory.success else 0.0,
        stalls / max(1, n),
        math.log1p(n) / 10.0,
        max(-1.0, min(1.0, avg_reward)),
        max(0.0, min(1.0, duration / 300.0)),
    ]
    return [*bag, *extras]


@dataclass(frozen=True, slots=True)
class RetrievedTrajectory:
    """Найденная траектория + дистанция в embedding-пространстве."""

    rowid: int
    distance: float
    game_id: str
    offer_id: str
    session_id: str
    success: bool
    started_at: float


class TrajectoryIndex:
    """Индекс траекторий в sqlite-vec (файл или :memory: для тестов)."""

    def __init__(self, path: Path | str = _DEFAULT_DB) -> None:
        target = str(path)
        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(target)
        # Включаем загрузку расширений явно: сборки python-build-standalone
        # (uv, CI) по умолчанию отдают "not authorized", системный CPython —
        # нет; повторное включение безвредно.
        self._conn.enable_load_extension(True)
        sqlite_vec.load(self._conn)
        self._conn.execute(
            f"""
            CREATE VIRTUAL TABLE IF NOT EXISTS trajectories USING vec0(
                embedding float[{EMBED_DIM}],
                +game_id text,
                +offer_id text,
                +session_id text,
                +success int,
                +started_at integer
            )
            """
        )
        self._conn.commit()

    def add(self, trajectory: Trajectory) -> int:
        """Проиндексировать траекторию; возвращает rowid."""
        cursor = self._conn.execute(
            """
            INSERT INTO trajectories(embedding, game_id, offer_id, session_id, success, started_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                sqlite_vec.serialize_float32(trajectory_embedding(trajectory)),
                trajectory.game_id,
                trajectory.offer_id,
                trajectory.session_id,
                1 if trajectory.success else 0,
                int(trajectory.started_at),
            ),
        )
        self._conn.commit()
        return int(cursor.lastrowid or 0)

    def search(
        self,
        query: Trajectory | Sequence[float],
        *,
        k: int = 5,
        exclude_session: str | None = None,
    ) -> list[RetrievedTrajectory]:
        """top-k похожих траекторий (L2); запрос — траектория или вектор."""
        if k < 1:
            raise ValueError("k должен быть >= 1")
        embedding = trajectory_embedding(query) if isinstance(query, Trajectory) else list(query)
        if len(embedding) != EMBED_DIM:
            raise ValueError(f"эмбеддинг должен иметь {EMBED_DIM} измерений")
        rows = self._conn.execute(
            """
            SELECT rowid, distance, game_id, offer_id, session_id, success, started_at
            FROM trajectories
            WHERE embedding MATCH ? AND k = ?
            ORDER BY distance
            """,
            (sqlite_vec.serialize_float32(embedding), k + (1 if exclude_session else 0)),
        ).fetchall()
        results = [
            RetrievedTrajectory(
                rowid=int(row[0]),
                distance=float(row[1]),
                game_id=str(row[2]),
                offer_id=str(row[3]),
                session_id=str(row[4]),
                success=bool(row[5]),
                started_at=float(row[6]),
            )
            for row in rows
        ]
        if exclude_session is not None:
            results = [item for item in results if item.session_id != exclude_session]
        return results[:k]

    def __len__(self) -> int:
        row = self._conn.execute("SELECT count(*) FROM trajectories").fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> TrajectoryIndex:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
