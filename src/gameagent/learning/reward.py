"""Расчёт награды за шаг: +1 прогресс, -1 таймаут, бонус за скорость (V2.1)."""

from __future__ import annotations

from gameagent.config import RewardConfig
from gameagent.models import StepRecord, Trajectory

# Итоговые исходы траектории — их не считаем в reward (outcome ведёт себя
# как "финал", награда reward считается по шагам).
_NEUTRAL_SUFFIXES = ("accepted", "declined", "invalid", "failed")


def compute_reward(
    state: str,
    outcome: str,
    elapsed_s: float,
    config: RewardConfig,
) -> float:
    """Награда одного шага по таблице конфига (полный цикл в reward)."""
    if outcome in config.progress_states or state in config.progress_states:
        return config.progress
    if outcome == "timeout":
        return config.timeout
    if outcome.startswith("reward"):
        return config.progress
    if outcome in _NEUTRAL_SUFFIXES or outcome.startswith(_NEUTRAL_SUFFIXES):
        return config.neutral
    if outcome in {"wait", "stalled", "no_ad", "error"}:
        return config.neutral
    # Остальные исходы (state_change, click, ...): прогрессом не считаем.
    if outcome == "state_change":
        return config.neutral
    # Бонус за скорость — на итоговом счётчике сессии (см. trajectory_total_reward).
    return config.neutral


def trajectory_total_reward(
    trajectory: Trajectory,
    config: RewardConfig,
    *,
    build_hash: str = "",
) -> float:
    """Сумма наград + скоростной бонус, если проход быстрее порога."""
    total = sum(compute_reward(step.state, step.outcome, 0.0, config) for step in trajectory.steps)
    if config.speed_bonus and trajectory.finished_at is not None and trajectory.success:
        duration = trajectory.finished_at - trajectory.started_at
        if 0 < duration <= config.speed_bonus_threshold_s:
            total += config.speed_bonus
    return total


def with_rewards(
    steps: tuple[StepRecord, ...],
    config: RewardConfig,
    *,
    session_id: str = "",
    build_hash: str = "",
    policy_version: str = "",
) -> tuple[StepRecord, ...]:
    """Проставить reward/session/build/policy в каждом шаге (если пусто)."""
    return tuple(
        StepRecord(
            timestamp=step.timestamp,
            state=step.state,
            action=step.action,
            outcome=step.outcome,
            extra=step.extra,
            reward=step.reward
            if step.reward
            else compute_reward(step.state, step.outcome, 0.0, config),
            session_id=step.session_id or session_id,
            build_hash=step.build_hash or build_hash,
            policy_version=step.policy_version or policy_version,
        )
        for step in steps
    )
