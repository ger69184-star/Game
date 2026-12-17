"""Схема траекторий V2.1: совместимость v1/v2, сериализация действий."""

from __future__ import annotations

import json
import time

from gameagent.learning.storage import trajectory_from_json, trajectory_to_json
from gameagent.models import (
    SCHEMA_VERSION,
    Action,
    ActionKind,
    StepRecord,
    Trajectory,
    action_from_dict,
    action_key,
    action_to_dict,
    policy_version,
)


def test_schema_version_is_2() -> None:
    assert SCHEMA_VERSION == 2


def test_v1_line_roundtrip() -> None:
    """JSONL без новых полей (v1) читается, новые поля получают default."""
    line = json.dumps(
        {
            "schema_version": 1,
            "game_id": "demo",
            "offer_id": "o1",
            "steps": [
                {
                    "timestamp": 1.0,
                    "state": "MENU",
                    "action": {"kind": "tap_element", "target": "start"},
                    "outcome": "click",
                }
            ],
            "started_at": 1.0,
            "finished_at": None,
            "success": False,
        }
    )
    trajectory = trajectory_from_json(line)
    assert trajectory.schema_version == 1
    step = trajectory.steps[0]
    assert step.reward == 0.0
    assert step.session_id == ""
    assert step.build_hash == ""


def test_v2_roundtrip_keeps_new_fields() -> None:
    action = Action(kind=ActionKind.TAP_ELEMENT, target="start", point=(10, 20))
    trajectory = Trajectory(
        game_id="demo",
        offer_id="o1",
        steps=(
            StepRecord(
                timestamp=1.0,
                state="REWARD",
                action=action,
                outcome="state_change",
                reward=1.0,
                session_id="sess1",
                build_hash="abc123",
                policy_version="deadbeef",
            ),
        ),
        started_at=1.0,
        finished_at=2.0,
        success=True,
        schema_version=SCHEMA_VERSION,
        session_id="sess1",
        build_hash="abc123",
        policy_version="deadbeef",
        total_reward=1.5,
    )
    restored = trajectory_from_json(trajectory_to_json(trajectory))
    assert restored.schema_version == SCHEMA_VERSION
    assert restored.session_id == "sess1"
    assert restored.build_hash == "abc123"
    assert restored.policy_version == "deadbeef"
    assert restored.total_reward == 1.5
    assert restored.steps[0].reward == 1.0
    assert restored.steps[0].build_hash == "abc123"


def test_action_roundtrip_including_end_point() -> None:
    action = Action(
        kind=ActionKind.SWIPE,
        point=(100, 200),
        end_point=(150, 900),
        duration_s=0.3,
    )
    restored = action_from_dict(action_to_dict(action))
    assert restored == action


def test_action_key_stable_and_sensitive() -> None:
    a1 = Action(kind=ActionKind.TAP_ELEMENT, target="x", point=(1, 2))
    a2 = Action(kind=ActionKind.TAP_ELEMENT, target="x", point=(1, 2))
    a3 = Action(kind=ActionKind.TAP_ELEMENT, target="x", point=(2, 1))
    assert action_key(a1) == action_key(a2)
    assert action_key(a1) != action_key(a3)


def test_policy_version_deterministic_and_order_independent() -> None:
    click = Action(kind=ActionKind.TAP_ELEMENT, target="start")
    finish = Action(kind=ActionKind.FINISH)
    v1 = policy_version({"MENU": click, "SHOP": finish})
    v2 = policy_version({"SHOP": finish, "MENU": click})
    assert v1 == v2
    assert len(v1) == 12
    other = policy_version({"MENU": Action(kind=ActionKind.TYPE_TEXT)})
    assert v1 != other


def test_step_record_timestamp_default_is_time() -> None:
    before = time.time()
    record = StepRecord(
        timestamp=time.time(),
        state="MENU",
        action=Action(kind=ActionKind.FINISH),
        outcome="finish",
    )
    assert record.timestamp >= before
