"""Награды V2.1: таблица из конфига, бонус за скорость, обогащение шагов."""

from __future__ import annotations

from gameagent.config import RewardConfig
from gameagent.learning.reward import (
    compute_reward,
    is_clean_run,
    reward_breakdown,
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


def _traj(
    *, finished: float, success: bool, outcomes: tuple[str, ...] = ("ok", "ok")
) -> Trajectory:
    steps = tuple(
        StepRecord(
            timestamp=float(i),
            state="MENU",
            action=Action(kind=ActionKind.TAP_POINT, point=(1, 1)),
            outcome=outcome,
        )
        for i, outcome in enumerate(outcomes)
    )
    return Trajectory(
        game_id="demo",
        offer_id="o1",
        steps=steps,
        started_at=100.0,
        finished_at=finished,
        success=success,
    )


def test_breakdown_encourages_quality_over_speed() -> None:
    """V5: максимум — в полосе скорости И чисто; слишком быстро — меньше."""
    config = RewardConfig()  # defaults: success 2, clean 1, band [60..120], rush -1
    in_band_clean = reward_breakdown(_traj(finished=190.0, success=True), config)  # 90с
    fast_clean = reward_breakdown(_traj(finished=130.0, success=True), config)  # 30с < min
    slow_dirty = reward_breakdown(
        _traj(finished=400.0, success=True, outcomes=("ok", "bad_action:x")), config
    )
    assert in_band_clean == {"steps": 0.0, "success": 2.0, "speed": 0.5, "rush": 0.0, "clean": 1.0}
    assert fast_clean["speed"] == 0.0
    assert fast_clean["rush"] == -1.0  # анти-гонка: быстрее min → штраф
    assert slow_dirty["speed"] == 0.0 and slow_dirty["clean"] == 0.0
    # Аксиома: аккуратный проход в полосе ценится выше «молнии».
    total_band = sum(in_band_clean.values())
    total_fast = sum(fast_clean.values())
    assert total_band > total_fast


def test_rush_penalty_bounds() -> None:
    config = RewardConfig(success_bonus=2.0, rush_penalty=0.0, clean_run_bonus=0.0)
    # rush_penalty=0: быстрый успех просто без скоростного бонуса.
    parts = reward_breakdown(_traj(finished=120.0, success=True), config)  # 20с
    assert parts["rush"] == 0.0
    assert parts["speed"] == 0.0


def test_success_bonus_is_the_main_signal() -> None:
    config = RewardConfig()
    failed = reward_breakdown(_traj(finished=190.0, success=False), config)
    assert failed["success"] == 0.0
    assert failed["clean"] == 0.0  # чистый провал не поощряется


def test_clean_run_requires_no_dirty_outcomes() -> None:
    config = RewardConfig(clean_run_bonus=1.0)
    clean = _traj(finished=190.0, success=True, outcomes=("ok", "element_not_found", "ok"))
    assert is_clean_run(clean) is False
    assert reward_breakdown(clean, config)["clean"] == 0.0
    dirty_adb = _traj(finished=190.0, success=True, outcomes=("ok", "adb_error:x"))
    assert is_clean_run(dirty_adb) is False
    ok_traj = _traj(finished=190.0, success=True, outcomes=("ok", "finish"))
    assert is_clean_run(ok_traj) is True


def test_total_reward_failure_no_bonus() -> None:
    # Провал: только сумма шагов reward_granted(1.0)+click(0.0), без бонусов.
    failed = _traj(finished=150.0, success=False, outcomes=("reward_granted", "click"))
    assert trajectory_total_reward(failed, CONFIG) == 1.0


def test_total_equals_sum_of_breakdown() -> None:
    trajectory = _traj(finished=190.0, success=True, outcomes=("reward_granted", "ok"))
    assert trajectory_total_reward(trajectory, CONFIG) == sum(
        reward_breakdown(trajectory, CONFIG).values()
    )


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
