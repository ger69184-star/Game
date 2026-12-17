"""Награды V2.1: таблица из конфига, бонус за скорость, обогащение шагов."""

from __future__ import annotations

from gameagent.config import RewardConfig
from gameagent.learning.reward import (
    compute_reward,
    trajectory_total_reward,
    with_rewards,
)
from gameagent.models import Action, ActionKind, StepRecord, Trajectory

CONFIG = RewardConfig(
    progress=1.0,
    timeout=-1.0,
    neutral=0.0,
    speed_bonus=0.5,
    speed_bonus_threshold_s=120.0,
    progress_states=("reward_granted",),
)


def test_progress_reward() -> None:
    assert compute_reward("MENU", "reward_granted", 0.0, CONFIG) == 1.0
    # state REWARD сам по себе не прогресс, пока не добавлен в progress_states
    assert compute_reward("REWARD", "click", 0.0, CONFIG) == 0.0
    # а после добавления в конфиг — прогресс:
    with_states = RewardConfig(progress_states=("REWARD",))
    assert compute_reward("REWARD", "click", 0.0, with_states) == 1.0
    assert compute_reward("MENU", "state_change", 0.0, CONFIG) == 0.0


def test_timeout_reward() -> None:
    assert compute_reward("MENU", "timeout", 0.0, CONFIG) == -1.0


def test_neutral_outcomes() -> None:
    for outcome in ("click", "wait", "stalled", "no_ad", "error", "accepted"):
        assert compute_reward("MENU", outcome, 0.0, CONFIG) == 0.0


def test_config_values_are_used() -> None:
    strict = RewardConfig(progress=2.0, timeout=-3.0, neutral=0.1)
    assert compute_reward("MENU", "reward_granted", 0.0, strict) == 2.0
    assert compute_reward("MENU", "timeout", 0.0, strict) == -3.0
    assert compute_reward("MENU", "click", 0.0, strict) == 0.1


def _steps() -> tuple[StepRecord, ...]:
    return (
        StepRecord(
            timestamp=1.0,
            state="MENU",
            action=Action(kind=ActionKind.TAP_ELEMENT, target="start"),
            outcome="reward_granted",
        ),
        StepRecord(
            timestamp=2.0,
            state="COMBAT",
            action=Action(kind=ActionKind.TAP_POINT, point=(1, 1)),
            outcome="click",
        ),
    )


def test_total_reward_fast_success_gets_bonus() -> None:
    trajectory = Trajectory(
        game_id="demo",
        offer_id="o1",
        steps=_steps(),
        started_at=100.0,
        finished_at=150.0,  # 50с < 120с → бонус
        success=True,
    )
    # reward шагов: 1.0 (progress) + 0.0 (click) = 1.0; бонус 0.5
    assert trajectory_total_reward(trajectory, CONFIG) == 1.5


def test_total_reward_slow_success_no_bonus() -> None:
    trajectory = Trajectory(
        game_id="demo",
        offer_id="o1",
        steps=_steps(),
        started_at=100.0,
        finished_at=400.0,  # 300с > 120с
        success=True,
    )
    assert trajectory_total_reward(trajectory, CONFIG) == 1.0


def test_total_reward_failure_no_bonus() -> None:
    trajectory = Trajectory(
        game_id="demo",
        offer_id="o1",
        steps=_steps(),
        started_at=100.0,
        finished_at=150.0,
        success=False,
    )
    assert trajectory_total_reward(trajectory, CONFIG) == 1.0


def test_with_rewards_enriches_steps() -> None:
    enriched = with_rewards(
        _steps(),
        CONFIG,
        session_id="sess",
        build_hash="bld",
        policy_version="pol",
    )
    assert enriched[0].reward == 1.0  # reward_granted → progress
    assert enriched[1].reward == 0.0
    assert all(step.session_id == "sess" for step in enriched)
    assert all(step.build_hash == "bld" for step in enriched)
    assert all(step.policy_version == "pol" for step in enriched)


def test_with_rewards_keeps_existing_values() -> None:
    filled = StepRecord(
        timestamp=1.0,
        state="MENU",
        action=Action(kind=ActionKind.FINISH),
        outcome="timeout",
        reward=-2.5,
        session_id="orig",
    )
    enriched = with_rewards((filled,), CONFIG, session_id="new")
    assert enriched[0].reward == -2.5  # уже заполненная награда не трогается
    assert enriched[0].session_id == "orig"
