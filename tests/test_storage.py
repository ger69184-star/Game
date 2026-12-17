"""Юнит-тесты JSONL-хранилища траекторий."""

from __future__ import annotations

from pathlib import Path

import pytest

from gameagent.learning.storage import (
    JsonlTrajectoryStore,
    TrajectoryStorageError,
    trajectory_from_json,
    trajectory_to_json,
)
from gameagent.models import Action, ActionKind, StepRecord, Trajectory


def _step(ts: float, state: str, action: Action, outcome: str = "ok") -> StepRecord:
    return StepRecord(
        timestamp=ts,
        state=state,
        action=action,
        outcome=outcome,
        extra={"step": "1"},
    )


def _trajectory(
    game_id: str = "g1",
    offer_id: str = "o1",
    started_at: float = 100.0,
    success: bool = True,
) -> Trajectory:
    return Trajectory(
        game_id=game_id,
        offer_id=offer_id,
        steps=(
            _step(
                started_at,
                "menu",
                Action(kind=ActionKind.TAP_POINT, point=(10, 20)),
            ),
            _step(
                started_at + 1,
                "battle",
                Action(
                    kind=ActionKind.SWIPE,
                    point=(0, 0),
                    end_point=(100, 100),
                    duration_s=None,
                ),
                outcome="ok",
            ),
            _step(
                started_at + 2,
                "shop",
                Action(kind=ActionKind.TYPE_TEXT, text="hello"),
                outcome="element_not_found",
            ),
            _step(started_at + 3, "ad", Action(kind=ActionKind.WAIT, duration_s=5.0)),
            _step(
                started_at + 4,
                "level_complete",
                Action(kind=ActionKind.TAP_ELEMENT, target="next_btn"),
            ),
        ),
        started_at=started_at,
        finished_at=started_at + 10,
        success=success,
    )


def test_json_roundtrip_all_action_kinds() -> None:
    original = _trajectory()
    restored = trajectory_from_json(trajectory_to_json(original))
    assert restored == original


def test_save_and_list(tmp_path: Path) -> None:
    store = JsonlTrajectoryStore(tmp_path / "tr")
    store.save(_trajectory(offer_id="o1", started_at=100.0))
    store.save(_trajectory(offer_id="o2", started_at=200.0))
    store.save(_trajectory(game_id="other", offer_id="o3", started_at=300.0))

    everything = store.list()
    assert len(everything) == 3
    assert everything[0].offer_id == "o3"  # сортировка по started_at desc

    only_g1 = store.list(game_id="g1")
    assert [t.offer_id for t in only_g1] == ["o2", "o1"]

    limited = store.list(limit=2)
    assert len(limited) == 2

    files = list((tmp_path / "tr").glob("*.jsonl"))
    assert len(files) == 2  # по файлу на игру


def test_list_empty_dir(tmp_path: Path) -> None:
    store = JsonlTrajectoryStore(tmp_path / "missing")
    assert store.list() == ()


def test_list_invalid_limit(tmp_path: Path) -> None:
    store = JsonlTrajectoryStore(tmp_path)
    store.save(_trajectory())
    assert store.list(limit=0) == ()


def test_corrupt_line_raises(tmp_path: Path) -> None:
    store = JsonlTrajectoryStore(tmp_path)
    store.save(_trajectory())
    path = tmp_path / "g1.jsonl"
    path.write_text(path.read_text(encoding="utf-8") + "{broken json\n", encoding="utf-8")
    with pytest.raises(TrajectoryStorageError, match="битый файл"):
        store.list()


def test_game_id_is_sanitized_in_filename(tmp_path: Path) -> None:
    store = JsonlTrajectoryStore(tmp_path)
    store.save(_trajectory(game_id="my/game:2"))
    assert (tmp_path / "my_game_2.jsonl").is_file()
