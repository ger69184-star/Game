"""Dataset: фильтры, parquet-раундтрип, архивация старых сессий (V2.1)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from gameagent.learning.dataset import Dataset, StepRow, archive_old_sessions
from gameagent.learning.storage import JsonlTrajectoryStore
from gameagent.models import Action, ActionKind, StepRecord, Trajectory


def _trajectory(
    game_id: str,
    *,
    started_at: float,
    success: bool = False,
    policy: str = "pol-a",
    session: str = "s1",
    n_steps: int = 2,
) -> Trajectory:
    steps = tuple(
        StepRecord(
            timestamp=started_at + i,
            state="MENU",
            action=Action(kind=ActionKind.TAP_ELEMENT, target="start"),
            outcome="click",
            reward=0.5,
            session_id=session,
            build_hash="bld",
            policy_version=policy,
        )
        for i in range(n_steps)
    )
    return Trajectory(
        game_id=game_id,
        offer_id="o1",
        steps=steps,
        started_at=started_at,
        finished_at=started_at + 10,
        success=success,
        session_id=session,
        build_hash="bld",
        policy_version=policy,
        total_reward=sum(step.reward for step in steps),
    )


def test_load_and_filters(tmp_path: Path) -> None:
    storage = JsonlTrajectoryStore(tmp_path)
    now = 1_700_000_000.0
    storage.save(_trajectory("demo", started_at=now, policy="pol-a"))
    storage.save(_trajectory("demo", started_at=now + 100, policy="pol-b", session="s2"))
    storage.save(_trajectory("other", started_at=now + 200, policy="pol-a", session="s3"))

    everything = Dataset.load(tmp_path)
    assert len(everything) == 6

    demo = Dataset.load(tmp_path, game_id="demo")
    assert len(demo) == 4
    assert {row.game_id for row in demo} == {"demo"}

    pol_b = Dataset.load(tmp_path, policy_version="pol-b")
    assert len(pol_b) == 2
    assert {row.session_id for row in pol_b} == {"s2"}

    later = Dataset.load(tmp_path, date_from=datetime.fromtimestamp(now + 150))
    assert len(later) == 2
    assert {row.game_id for row in later} == {"other"}

    between = Dataset.load(
        tmp_path,
        date_from=datetime.fromtimestamp(now - 10),
        date_to=datetime.fromtimestamp(now + 50),
    )
    assert len(between) == 2


def test_parquet_roundtrip(tmp_path: Path) -> None:
    rows = [
        StepRow(
            ts=1.0 + i,
            game_id="demo",
            state="COMBAT",
            action=Action(kind=ActionKind.TAP_POINT, point=(i, i)),
            outcome="click",
            reward=1.0,
            session_id="s",
            build_hash="b",
            policy_version="p",
            schema_version=2,
        )
        for i in range(3)
    ]
    dataset = Dataset(rows)
    path = dataset.to_parquet(tmp_path / "rows.parquet")
    restored = Dataset.from_parquet(path)
    assert len(restored) == 3
    assert restored.rows[0].action == rows[0].action
    assert restored.rows[2].reward == 1.0
    assert restored.rows[1].schema_version == 2


def test_archive_old_sessions(tmp_path: Path) -> None:
    storage = JsonlTrajectoryStore(tmp_path / "trajectories")
    now = 1_700_000_000.0
    old = _trajectory("demo", started_at=now, session="old")
    fresh = _trajectory("demo", started_at=now + 10_000, session="fresh")
    storage.save(old)
    storage.save(fresh)

    cutoff = datetime.fromtimestamp(now + 5_000)
    written = archive_old_sessions(
        tmp_path / "trajectories", older_than=cutoff, archive_dir=tmp_path / "archive"
    )
    assert len(written) == 1
    assert written[0].is_file()

    # Свежая сессия осталась в JSONL, старая уехала в parquet
    # (внутри — по 2 шага на сессию, сравниваем уникальные session_id).
    remaining = Dataset.load(tmp_path / "trajectories")
    assert sorted({row.session_id for row in remaining}) == ["fresh"]
    archived = Dataset.from_parquet(written[0])
    assert sorted({row.session_id for row in archived}) == ["old"]

    # Повторный вызов ничего не двигает (старых уже нет).
    assert (
        archive_old_sessions(
            tmp_path / "trajectories", older_than=cutoff, archive_dir=tmp_path / "archive"
        )
        == []
    )


def test_archive_appends_to_existing_parquet(tmp_path: Path) -> None:
    storage = JsonlTrajectoryStore(tmp_path / "trajectories")
    now = 1_700_000_000.0
    cutoff = datetime.fromtimestamp(now + 100)

    storage.save(_trajectory("demo", started_at=now, session="first"))
    archive_old_sessions(
        tmp_path / "trajectories", older_than=cutoff, archive_dir=tmp_path / "archive"
    )
    storage.save(_trajectory("demo", started_at=now + 10, session="second"))
    # Обе сессии старше cutoff → вторая дозаписывается в тот же parquet.
    written = archive_old_sessions(
        tmp_path / "trajectories", older_than=cutoff, archive_dir=tmp_path / "archive"
    )

    assert len(written) == 1
    archived = Dataset.from_parquet(written[0])
    assert sorted({row.session_id for row in archived}) == ["first", "second"]


def test_archive_missing_dir_is_noop(tmp_path: Path) -> None:
    assert (
        archive_old_sessions(
            tmp_path / "nope", older_than=datetime.now(), archive_dir=tmp_path / "archive"
        )
        == []
    )


def test_filter_chains(tmp_path: Path) -> None:
    storage = JsonlTrajectoryStore(tmp_path)
    now = 1_700_000_000.0
    storage.save(_trajectory("demo", started_at=now, policy="pol-a"))
    chained = (
        Dataset.load(tmp_path)
        .filter(game_id="demo")
        .filter(policy_version="pol-a")
        .filter(date_to=datetime.fromtimestamp(now + 5))
    )
    assert len(chained) == 2
