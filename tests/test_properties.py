"""Property-based тесты (hypothesis, V2.3).

CI: 200 примеров (по умолчанию). Nightly/полный прогон:
    GAMEAGENT_HYPOTHESIS_EXAMPLES=5000 uv run pytest tests/test_properties.py
"""

from __future__ import annotations

import os

from hypothesis import given, settings
from hypothesis import strategies as st

from gameagent.control.input import validate_action
from gameagent.learning.replay import priority
from gameagent.learning.storage import trajectory_from_json, trajectory_to_json
from gameagent.models import (
    SCHEMA_VERSION,
    Action,
    ActionKind,
    CanonicalState,
    StepRecord,
    Trajectory,
    action_from_dict,
    action_to_dict,
)
from gameagent.planner.transfer import StateMapping

EXAMPLES = int(os.environ.get("GAMEAGENT_HYPOTHESIS_EXAMPLES", "200"))
PROP = settings(max_examples=EXAMPLES, deadline=None)

_KIND_FIELDS = st.one_of(
    st.fixed_dictionaries(
        {"kind": st.just(ActionKind.TAP_POINT)},
        optional={
            "point": st.tuples(st.integers(-100, 3000), st.integers(-100, 5000)),
        },
    ),
    st.fixed_dictionaries(
        {"kind": st.just(ActionKind.TAP_ELEMENT)},
        optional={"target": st.text(max_size=20)},
    ),
    st.fixed_dictionaries(
        {"kind": st.just(ActionKind.SWIPE)},
        optional={
            "point": st.tuples(st.integers(0, 1000), st.integers(0, 2000)),
            "end_point": st.tuples(st.integers(0, 1000), st.integers(0, 2000)),
        },
    ),
    st.fixed_dictionaries(
        {"kind": st.just(ActionKind.TYPE_TEXT)},
        optional={"text": st.text(max_size=30)},
    ),
    st.fixed_dictionaries(
        {"kind": st.just(ActionKind.WAIT)},
        optional={"duration_s": st.floats(allow_nan=False, allow_infinity=False)},
    ),
    st.fixed_dictionaries({"kind": st.just(ActionKind.FINISH)}),
)


@st.composite
def _actions(draw: st.DrawFn) -> Action:
    fields = draw(_KIND_FIELDS)
    return Action(**fields)


@st.composite
def _trajectories(draw: st.DrawFn) -> Trajectory:
    n = draw(st.integers(min_value=0, max_value=6))
    steps = tuple(
        StepRecord(
            timestamp=draw(st.floats(0, 1e9, allow_nan=False, allow_infinity=False)),
            state=draw(st.text(max_size=15)),
            action=draw(_actions()),
            outcome=draw(st.text(max_size=20)),
            reward=draw(st.floats(-10, 10, allow_nan=False, allow_infinity=False)),
            session_id=draw(st.text(alphabet="abc123", max_size=10)),
        )
        for _ in range(n)
    )
    started = draw(st.floats(0, 1e9, allow_nan=False, allow_infinity=False))
    return Trajectory(
        game_id=draw(st.text(max_size=10)),
        offer_id=draw(st.text(max_size=10)),
        steps=steps,
        started_at=started,
        finished_at=draw(st.one_of(st.none(), st.floats(started, started + 1e6, allow_nan=False))),
        success=draw(st.booleans()),
        session_id=draw(st.text(alphabet="abc123", max_size=10)),
        total_reward=draw(st.floats(-100, 100, allow_nan=False, allow_infinity=False)),
    )


@given(_actions())
@PROP
def test_action_dict_roundtrip(action: Action) -> None:
    assert action_from_dict(action_to_dict(action)) == action


@given(_actions(), st.integers(1, 3000), st.integers(1, 5000))
@PROP
def test_validate_never_raises(action: Action, width: int, height: int) -> None:
    """Валидация входа: только строка-причина или None, никогда исключение."""
    result = validate_action(action, screen_size=(width, height))
    assert result is None or isinstance(result, str)


@given(_actions(), st.integers(1, 3000), st.integers(1, 5000))
@PROP
def test_out_of_bounds_never_passes(action: Action, width: int, height: int) -> None:
    """Точка строго вне экрана всегда отклоняется (не отправляется)."""
    if action.kind is ActionKind.TAP_POINT and action.point is not None:
        x, y = action.point
        if not (0 <= x < width and 0 <= y < height):
            assert validate_action(action, screen_size=(width, height)) is not None


@given(_trajectories())
@PROP
def test_trajectory_json_roundtrip(trajectory: Trajectory) -> None:
    restored = trajectory_from_json(trajectory_to_json(trajectory))
    assert restored.schema_version == SCHEMA_VERSION
    assert restored.game_id == trajectory.game_id
    assert restored.session_id == trajectory.session_id
    assert restored.total_reward == trajectory.total_reward
    assert len(restored.steps) == len(trajectory.steps)
    for original, back in zip(trajectory.steps, restored.steps, strict=True):
        assert back.action == original.action
        assert back.reward == original.reward


@given(st.integers(1, 10_000), st.integers(0, 500))
@PROP
def test_priority_monotone_in_stalls(steps: int, stalls: int) -> None:
    """Чем больше застреваний при равных шагах — тем выше приоритет."""
    assert priority(steps=steps, stalls=stalls + 1) > priority(steps=steps, stalls=stalls)


@given(st.text(max_size=40))
@PROP
def test_mapping_is_total(raw_state: str) -> None:
    """canonical() всегда возвращает каноническое состояние, любая строка."""
    mapping = StateMapping({"MENU": CanonicalState.MENU})
    assert isinstance(mapping.canonical(raw_state), CanonicalState)
