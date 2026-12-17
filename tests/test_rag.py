"""RAG v2: эмбеддинги и retrieval по похожим траекториям (V2.2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from gameagent.models import Action, ActionKind, StepRecord, Trajectory
from gameagent.planner.rag import (
    EMBED_DIM,
    TrajectoryIndex,
    trajectory_embedding,
)


def _trajectory(
    session: str,
    *,
    states: tuple[str, ...] = ("MENU", "COMBAT", "COMBAT"),
    success: bool = False,
    started_at: float = 1000.0,
) -> Trajectory:
    steps = tuple(
        StepRecord(
            timestamp=started_at + i,
            state=state,
            action=Action(kind=ActionKind.TAP_POINT, point=(i, i)),
            outcome="stalled" if i == 0 else "click",
            reward=0.5,
            session_id=session,
        )
        for i, state in enumerate(states)
    )
    return Trajectory(
        game_id="demo",
        offer_id=f"offer-{session}",
        steps=steps,
        started_at=started_at,
        finished_at=started_at + 30.0,
        success=success,
        session_id=session,
    )


def test_embedding_deterministic_and_sized() -> None:
    trajectory = _trajectory("a")
    first = trajectory_embedding(trajectory)
    second = trajectory_embedding(trajectory)
    assert first == second
    assert len(first) == EMBED_DIM


def test_embedding_differs_for_different_trajectories() -> None:
    a = trajectory_embedding(_trajectory("a", states=("MENU", "SHOP")))
    b = trajectory_embedding(_trajectory("b", states=("COMBAT", "AD", "LOADING"), success=True))
    assert a != b


def test_index_add_search_self_first() -> None:
    with TrajectoryIndex(":memory:") as index:
        target = _trajectory("target", states=("MENU", "REWARD"), success=True)
        index.add(target)
        index.add(_trajectory("other", states=("COMBAT", "COMBAT", "AD")))
        assert len(index) == 2

        results = index.search(target, k=2)
        assert len(results) == 2
        assert results[0].session_id == "target"
        assert results[0].distance == pytest.approx(0.0, abs=1e-5)
        assert results[0].success is True


def test_search_k_limits_and_exclude_session() -> None:
    with TrajectoryIndex(":memory:") as index:
        target = _trajectory("target")
        index.add(target)
        index.add(_trajectory("near", states=("MENU", "COMBAT", "COMBAT")))
        index.add(_trajectory("far", states=("AD", "LOADING", "SHOP", "MENU")))

        top1 = index.search(target, k=1)
        assert len(top1) == 1

        without_self = index.search(target, k=5, exclude_session="target")
        assert [item.session_id for item in without_self] == ["near", "far"]


def test_search_rejects_bad_args() -> None:
    with TrajectoryIndex(":memory:") as index:
        index.add(_trajectory("a"))
        with pytest.raises(ValueError, match="k"):
            index.search(_trajectory("b"), k=0)
        with pytest.raises(ValueError, match="13"):
            index.search([0.0, 1.0], k=1)


def test_index_persists_to_file(tmp_path: Path) -> None:
    path = tmp_path / "idx.db"
    with TrajectoryIndex(path) as index:
        index.add(_trajectory("persisted"))
    with TrajectoryIndex(path) as reopened:
        assert len(reopened) == 1
        results = reopened.search(_trajectory("query"), k=1)
        assert results[0].session_id == "persisted"
