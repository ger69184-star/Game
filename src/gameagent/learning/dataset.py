"""Dataset над логами траекторий с фильтрацией и архивацией в parquet (V2.1)."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from gameagent.learning.storage import (
    DEFAULT_TRAJECTORIES_DIR,
    TrajectoryStorageError,
    trajectory_from_json,
)
from gameagent.models import (
    SCHEMA_VERSION,
    Action,
    Trajectory,
    action_from_dict,
    action_to_dict,
)

_ARCHIVE_DIR = Path("data/archive")


@dataclass(frozen=True, slots=True)
class StepRow:
    """Плоская строка шага для анализа/обучения (объединение шага и сессии)."""

    ts: float
    game_id: str
    state: str
    action: Action
    outcome: str
    reward: float
    session_id: str
    build_hash: str
    policy_version: str
    schema_version: int


def _rows_from_trajectory(trajectory: Trajectory) -> list[StepRow]:
    return [
        StepRow(
            ts=step.timestamp,
            game_id=trajectory.game_id,
            state=step.state,
            action=step.action,
            outcome=step.outcome,
            reward=step.reward,
            session_id=step.session_id or trajectory.session_id,
            build_hash=step.build_hash or trajectory.build_hash,
            policy_version=step.policy_version or trajectory.policy_version,
            schema_version=trajectory.schema_version,
        )
        for step in trajectory.steps
    ]


class Dataset:
    """Неизменяемое множество шагов с фильтрацией по игре/политике/датам."""

    def __init__(self, rows: Sequence[StepRow]) -> None:
        self._rows = tuple(rows)

    @classmethod
    def load(
        cls,
        directory: Path | str = DEFAULT_TRAJECTORIES_DIR,
        *,
        game_id: str | None = None,
        policy_version: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> Dataset:
        """Прочитать все *.jsonl (наивно: naive-datetime трактуется как UTC)."""
        directory = Path(directory)
        rows: list[StepRow] = []
        if directory.is_dir():
            for path in sorted(directory.glob("*.jsonl")):
                try:
                    for line in path.read_text(encoding="utf-8").splitlines():
                        if line.strip():
                            rows.extend(_rows_from_trajectory(trajectory_from_json(line)))
                except (OSError, KeyError, ValueError) as exc:
                    raise TrajectoryStorageError(f"битый файл {path}: {exc}") from exc
        dataset = cls(rows)
        return dataset.filter(
            game_id=game_id,
            policy_version=policy_version,
            date_from=date_from,
            date_to=date_to,
        )

    @classmethod
    def from_trajectories(cls, trajectories: Sequence[Trajectory]) -> Dataset:
        rows: list[StepRow] = []
        for trajectory in trajectories:
            rows.extend(_rows_from_trajectory(trajectory))
        return cls(rows)

    @classmethod
    def from_parquet(cls, path: Path | str) -> Dataset:
        table = pq.read_table(Path(path))
        columns = table.to_pydict()
        rows = [
            StepRow(
                ts=float(columns["ts"][i]),
                game_id=str(columns["game_id"][i]),
                state=str(columns["state"][i]),
                action=action_from_dict(json.loads(str(columns["action_json"][i]))),
                outcome=str(columns["outcome"][i]),
                reward=float(columns["reward"][i]),
                session_id=str(columns["session_id"][i]),
                build_hash=str(columns["build_hash"][i]),
                policy_version=str(columns["policy_version"][i]),
                schema_version=int(columns["schema_version"][i]),
            )
            for i in range(table.num_rows)
        ]
        return cls(rows)

    def filter(
        self,
        *,
        game_id: str | None = None,
        policy_version: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> Dataset:
        rows = self._rows
        if game_id is not None:
            rows = tuple(row for row in rows if row.game_id == game_id)
        if policy_version is not None:
            rows = tuple(row for row in rows if row.policy_version == policy_version)
        if date_from is not None:
            start = date_from.timestamp()
            rows = tuple(row for row in rows if row.ts >= start)
        if date_to is not None:
            end = date_to.timestamp()
            rows = tuple(row for row in rows if row.ts < end)
        return Dataset(rows)

    @property
    def rows(self) -> tuple[StepRow, ...]:
        return self._rows

    def __len__(self) -> int:
        return len(self._rows)

    def __iter__(self) -> Iterator[StepRow]:
        return iter(self._rows)

    def to_parquet(self, path: Path | str) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        table = pa.table(
            {
                "ts": pa.array([row.ts for row in self._rows], pa.float64()),
                "game_id": pa.array([row.game_id for row in self._rows], pa.string()),
                "state": pa.array([row.state for row in self._rows], pa.string()),
                "action_json": pa.array(
                    [
                        json.dumps(action_to_dict(row.action), ensure_ascii=False)
                        for row in self._rows
                    ],
                    pa.string(),
                ),
                "outcome": pa.array([row.outcome for row in self._rows], pa.string()),
                "reward": pa.array([row.reward for row in self._rows], pa.float64()),
                "session_id": pa.array([row.session_id for row in self._rows], pa.string()),
                "build_hash": pa.array([row.build_hash for row in self._rows], pa.string()),
                "policy_version": pa.array([row.policy_version for row in self._rows], pa.string()),
                "schema_version": pa.array([row.schema_version for row in self._rows], pa.int32()),
            }
        )
        pq.write_table(table, target)
        return target


def archive_old_sessions(
    directory: Path | str = DEFAULT_TRAJECTORIES_DIR,
    *,
    older_than: datetime,
    archive_dir: Path | str = _ARCHIVE_DIR,
) -> list[Path]:
    """Перенести траектории старше older_than в parquet (data/archive/).

    Парquet-файл — на игру (append по существующему). Освобождённые
    JSONL-строки удаляются; свежие сессии остаются на месте.
    Возвращает записанные parquet-файлы.
    """
    directory = Path(directory)
    archive_dir = Path(archive_dir)
    cutoff = older_than.timestamp()
    written: list[Path] = []
    if not directory.is_dir():
        return written

    for path in sorted(directory.glob("*.jsonl")):
        keep_lines: list[str] = []
        old_trajectories: list[Trajectory] = []
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise TrajectoryStorageError(f"не удалось прочитать {path}: {exc}") from exc
        for line in lines:
            if not line.strip():
                continue
            try:
                trajectory = trajectory_from_json(line)
            except (KeyError, ValueError) as exc:
                raise TrajectoryStorageError(f"битая строка в {path}: {exc}") from exc
            if trajectory.started_at < cutoff:
                old_trajectories.append(trajectory)
            else:
                keep_lines.append(line)
        if not old_trajectories:
            continue

        dataset = Dataset.from_trajectories(old_trajectories)
        target = archive_dir / f"{path.stem}.parquet"
        if target.is_file():
            existing = Dataset.from_parquet(target)
            dataset = Dataset([*existing.rows, *dataset.rows])
        dataset.to_parquet(target)
        written.append(target)

        if keep_lines:
            path.write_text("\n".join(keep_lines) + "\n", encoding="utf-8")
        else:
            path.unlink()
    return written


# Экспорт схемы — удобно для скриптов отчётов.
__all__ = [
    "SCHEMA_VERSION",
    "Dataset",
    "StepRow",
    "archive_old_sessions",
]
