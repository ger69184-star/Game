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


# Исходы, из-за которых проход считается «нечистым» (анти-качество).
_DIRTY_PREFIXES = ("bad_action", "adb_error", "unknown")
_DIRTY_OUTCOMES = frozenset({"element_not_found", "stalled"})


def is_dirty_outcome(outcome: str) -> bool:
    """Сбой ввода/захвата/залипания (используется и в metrics_report)."""
    if outcome in _DIRTY_OUTCOMES:
        return True
    return outcome.startswith(_DIRTY_PREFIXES)


def is_clean_run(trajectory: Trajectory) -> bool:
    """Ни одного сбоя ввода/захвата/залипания во всей сессии."""
    return not any(is_dirty_outcome(step.outcome) for step in trajectory.steps)


def reward_breakdown(
    trajectory: Trajectory,
    config: RewardConfig,
) -> dict[str, float]:
    """Разбивка награды сессии: шаги + поощрения/штрафы (для лога/метрик).

    Анти-«гонка на скорость» (V5):
    - success_bonus — главное: завершить оффер;
    - clean_run_bonus — поощрение за качество (нет ошибок/залипаний);
    - speed_bonus — только в полосе [speed_min_s, threshold];
    - rush_penalty — проход быстрее speed_min_s: бонуса нет, штраф.
    """
    parts: dict[str, float] = {
        "steps": sum(
            compute_reward(step.state, step.outcome, 0.0, config) for step in trajectory.steps
        ),
        "success": 0.0,
        "speed": 0.0,
        "rush": 0.0,
        "clean": 0.0,
    }
    if not trajectory.success or trajectory.finished_at is None:
        return parts
    parts["success"] = config.success_bonus
    duration = trajectory.finished_at - trajectory.started_at
    if duration < config.speed_min_s:
        parts["rush"] = config.rush_penalty
    elif duration <= config.speed_bonus_threshold_s:
        parts["speed"] = config.speed_bonus
    if is_clean_run(trajectory):
        parts["clean"] = config.clean_run_bonus
    return parts


def trajectory_total_reward(
    trajectory: Trajectory,
    config: RewardConfig,
    *,
    build_hash: str = "",
) -> float:
    """Сумма частей reward_breakdown (build_hash — для сигнатуры API)."""
    del build_hash
    return sum(reward_breakdown(trajectory, config).values())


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
