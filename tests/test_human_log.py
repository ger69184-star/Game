"""Журнал действий человека (V2.1): формат, валидация, файл дня."""

from __future__ import annotations

from pathlib import Path

import pytest

from gameagent.learning.humanlog import load_human_log, record_human_input

TS = 1_700_000_000.0


def test_record_creates_day_file(tmp_path: Path) -> None:
    path = record_human_input("click", 100, 200, 0.1, directory=tmp_path, now=TS)
    assert path.name.endswith(".jsonl")
    records = load_human_log(path)
    assert records == [{"ts": TS, "action_type": "click", "x": 100, "y": 200, "duration": 0.1}]


def test_record_appends_same_day(tmp_path: Path) -> None:
    record_human_input("click", 1, 2, directory=tmp_path, now=TS)
    path = record_human_input("swipe", 3, 4, 0.3, directory=tmp_path, now=TS + 60)
    records = load_human_log(path)
    assert len(records) == 2
    assert records[1]["action_type"] == "swipe"


def test_unknown_action_type_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        record_human_input("flick", 1, 1, directory=tmp_path)


def test_negative_duration_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        record_human_input("click", 1, 1, -0.5, directory=tmp_path)


def test_load_missing_file_is_empty(tmp_path: Path) -> None:
    assert load_human_log(tmp_path / "nope.jsonl") == []
