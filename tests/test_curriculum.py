"""Куррикулум: простые → сложные, статистика, персистентность (V2.1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from gameagent.planner.curriculum import Curriculum, LevelStats


def test_empty_levels_rejected() -> None:
    with pytest.raises(ValueError):
        Curriculum([])


def test_initial_order_is_declaration_order() -> None:
    curriculum = Curriculum(["easy", "normal", "hard"])
    assert curriculum.ordered() == ["easy", "normal", "hard"]
    assert curriculum.next_level() == "easy"


def test_mastered_levels_stay_first() -> None:
    curriculum = Curriculum(["easy", "normal", "hard"])
    curriculum.record("easy", success=True)
    curriculum.record("easy", success=True)  # rate = 1.0 → освоен
    curriculum.record("normal", success=False)
    assert curriculum.next_level() == "normal"
    assert curriculum.ordered()[0] == "easy"


def test_stats_and_success_rate() -> None:
    curriculum = Curriculum(["easy"])
    curriculum.record("easy", success=True)
    curriculum.record("easy", success=False)
    stats = curriculum.stats("easy")
    assert stats == LevelStats(attempts=2, successes=1)
    assert stats.success_rate == 0.5


def test_unknown_level_rejected() -> None:
    curriculum = Curriculum(["easy"])
    with pytest.raises(KeyError):
        curriculum.record("nightmare", success=True)


def test_persistence_across_instances(tmp_path: Path) -> None:
    path = tmp_path / "stats.json"
    first = Curriculum(["easy", "hard"], stats_path=path)
    first.record("easy", success=True)
    first.record("easy", success=True)

    second = Curriculum(["easy", "hard"], stats_path=path)
    assert second.stats("easy").attempts == 2
    assert second.next_level() == "hard"  # easy освоен → дальше hard


def test_all_mastered_returns_none() -> None:
    curriculum = Curriculum(["easy"])
    curriculum.record("easy", success=True)
    assert curriculum.next_level() is None
