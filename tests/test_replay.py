"""Приоритетный буфер опыта: формула, порядок, вытеснение (V2.1)."""

from __future__ import annotations

import math

from gameagent.learning.replay import ReplayBuffer, priority
from gameagent.models import Action, ActionKind, StepRecord, Trajectory


def _trajectory(session: str, *, n_steps: int, n_stalls: int) -> Trajectory:
    steps = tuple(
        StepRecord(
            timestamp=float(i),
            state="MENU",
            action=Action(kind=ActionKind.TAP_ELEMENT, target="x"),
            outcome="stalled" if i < n_stalls else "click",
        )
        for i in range(n_steps)
    )
    return Trajectory(
        game_id="demo",
        offer_id=session,
        steps=steps,
        started_at=0.0,
        finished_at=1.0,
        success=False,
        session_id=session,
    )


def test_priority_formula() -> None:
    # steps=10, stalls=3: sqrt(3) * ln(11)
    assert math.isclose(priority(steps=10, stalls=3), math.sqrt(3) * math.log(11))
    assert priority(steps=10, stalls=0) == 0.0  # чистая — нулевой приоритет
    assert priority(steps=0, stalls=5) == 0.0
    # Больше зависаний при равных шагах → выше приоритет.
    assert priority(steps=10, stalls=4) > priority(steps=10, stalls=1)


def test_stuck_trajectory_outranks_clean() -> None:
    clean = _trajectory("clean", n_steps=20, n_stalls=0)
    stuck = _trajectory("stuck", n_steps=20, n_stalls=5)
    buffer = ReplayBuffer(capacity=10)
    buffer.push(clean)
    buffer.push(stuck)
    popped = buffer.pop()
    assert popped is not None
    assert popped.session_id == "stuck"


def test_pop_returns_highest_priority() -> None:
    buffer = ReplayBuffer(capacity=10)
    buffer.push(_trajectory("a", n_steps=5, n_stalls=1))
    buffer.push(_trajectory("b", n_steps=50, n_stalls=10))
    buffer.push(_trajectory("c", n_steps=5, n_stalls=0))
    order = [buffer.pop().session_id for _ in range(3)]  # type: ignore[union-attr]
    assert order == ["b", "a", "c"]
    assert buffer.pop() is None


def test_overflow_evicts_lowest_priority() -> None:
    buffer = ReplayBuffer(capacity=2)
    buffer.push(_trajectory("weak", n_steps=4, n_stalls=1))
    buffer.push(_trajectory("mid", n_steps=4, n_stalls=3))
    buffer.push(_trajectory("strong", n_steps=4, n_stalls=8))
    assert len(buffer) == 2
    sessions = sorted(buffer.sample(2), key=lambda t: t.session_id)
    assert [t.session_id for t in sessions] == ["mid", "strong"]  # weak вытеснена


def test_explicit_stalls_override() -> None:
    buffer = ReplayBuffer(capacity=2)
    clean = _trajectory("clean", n_steps=10, n_stalls=0)
    stuck = _trajectory("stuck", n_steps=10, n_stalls=0)
    buffer.push(clean)
    buffer.push(stuck, stalls=7)
    popped = buffer.pop()
    assert popped is not None
    assert popped.session_id == "stuck"


def test_capacity_must_be_positive() -> None:
    import pytest

    with pytest.raises(ValueError):
        ReplayBuffer(capacity=0)
