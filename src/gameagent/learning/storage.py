"""Хранилище траекторий: JSONL в logs/trajectories/ (M2).

Одна строка = одна траектория целиком (внутри — шаги состояние→действие→
исход). Файл на игру: {game_id}.jsonl; append-safe, читается M4-индексом.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from gameagent.models import (
    StepRecord,
    Trajectory,
    action_from_dict,
    action_to_dict,
)

DEFAULT_TRAJECTORIES_DIR = Path("logs/trajectories")


class TrajectoryStorageError(RuntimeError):
    """Ошибка чтения/записи траекторий."""


def trajectory_to_json(trajectory: Trajectory) -> str:
    payload = {
        "schema_version": trajectory.schema_version,
        "session_id": trajectory.session_id,
        "build_hash": trajectory.build_hash,
        "policy_version": trajectory.policy_version,
        "total_reward": trajectory.total_reward,
        "game_id": trajectory.game_id,
        "offer_id": trajectory.offer_id,
        "started_at": trajectory.started_at,
        "finished_at": trajectory.finished_at,
        "success": trajectory.success,
        "steps": [
            {
                "timestamp": step.timestamp,
                "state": step.state,
                "outcome": step.outcome,
                "extra": dict(step.extra),
                "action": action_to_dict(step.action),
                "reward": step.reward,
                "session_id": step.session_id,
                "build_hash": step.build_hash,
                "policy_version": step.policy_version,
            }
            for step in trajectory.steps
        ],
    }
    return json.dumps(payload, ensure_ascii=False)


def trajectory_from_json(line: str) -> Trajectory:
    data = json.loads(line)
    steps = tuple(
        StepRecord(
            timestamp=float(step["timestamp"]),
            state=str(step["state"]),
            action=action_from_dict(step["action"]),
            outcome=str(step["outcome"]),
            extra={str(k): str(v) for k, v in dict(step.get("extra", {})).items()},
            # V2.1: старые строки (v1) получают default-значения.
            reward=float(step.get("reward", 0.0)),
            session_id=str(step.get("session_id", "")),
            build_hash=str(step.get("build_hash", "")),
            policy_version=str(step.get("policy_version", "")),
        )
        for step in data.get("steps", [])
    )
    return Trajectory(
        game_id=str(data["game_id"]),
        offer_id=str(data["offer_id"]),
        steps=steps,
        started_at=float(data["started_at"]),
        finished_at=(float(data["finished_at"]) if data.get("finished_at") is not None else None),
        success=bool(data["success"]),
        schema_version=int(data.get("schema_version", 1)),
        session_id=str(data.get("session_id", "")),
        build_hash=str(data.get("build_hash", "")),
        policy_version=str(data.get("policy_version", "")),
        total_reward=float(data.get("total_reward", 0.0)),
    )


class JsonlTrajectoryStore:
    """TrajectoryStore: append в logs/trajectories/{game_id}.jsonl."""

    def __init__(self, directory: Path | str = DEFAULT_TRAJECTORIES_DIR) -> None:
        self._dir = Path(directory)

    def _path_for(self, game_id: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in game_id)
        return self._dir / f"{safe}.jsonl"

    def save(self, trajectory: Trajectory) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        path = self._path_for(trajectory.game_id)
        try:
            with path.open("a", encoding="utf-8") as handle:
                handle.write(trajectory_to_json(trajectory) + "\n")
        except OSError as exc:
            raise TrajectoryStorageError(f"не удалось записать {path}: {exc}") from exc

    def list(self, *, game_id: str | None = None, limit: int = 100) -> Sequence[Trajectory]:
        """Прочитать траектории (последние `limit`), отфильтровав по игре."""
        if limit < 1:
            return ()
        trajectories: list[Trajectory] = []
        if game_id is not None:
            paths = [self._path_for(game_id)]
        elif self._dir.is_dir():
            paths = sorted(self._dir.glob("*.jsonl"))
        else:
            paths = []
        for path in paths:
            if not path.is_file():
                continue
            try:
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        trajectories.append(trajectory_from_json(line))
            except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
                raise TrajectoryStorageError(f"битый файл траекторий {path}: {exc}") from exc
        if game_id is not None:
            trajectories = [t for t in trajectories if t.game_id == game_id]
        trajectories.sort(key=lambda t: t.started_at, reverse=True)
        return tuple(trajectories[:limit])
