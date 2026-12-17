"""FSM-исполнитель оффера (M2): детерминированная политика по состояниям M1.

Цикл ограничен max_steps и step_timeout_s; каждая ошибка ввода/захвата
проходит через recovery, а каждый шаг логируется (state, action, outcome)
и попадает в траекторию.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING
from uuid import uuid4

from gameagent.build import get_build_hash
from gameagent.config import RewardConfig
from gameagent.control.input import execute_action
from gameagent.device import AdbError
from gameagent.learning.reward import reward_breakdown, with_rewards
from gameagent.logging_setup import get_logger
from gameagent.models import (
    SCHEMA_VERSION,
    Action,
    OfferResult,
    ScreenState,
    StepRecord,
    Trajectory,
)
from gameagent.models import policy_version as policy_version_of
from gameagent.perception.interfaces import (
    ElementDetector,
    OcrEngine,
    ScreenCapturer,
    StateClassifier,
)

if TYPE_CHECKING:
    from gameagent.control.interfaces import InputDriver, Recovery, RewardDetector
    from gameagent.learning.interfaces import TrajectoryStore
    from gameagent.planner.transfer import TransferPolicy


class FsmOfferExecutor:
    """OfferExecutor: состояние → политика → действие, пока награда или лимит."""

    def __init__(
        self,
        *,
        capturer: ScreenCapturer,
        ocr: OcrEngine,
        classifier: StateClassifier,
        driver: InputDriver,
        policy: Mapping[str, Action],
        reward_detector: RewardDetector,
        detector: ElementDetector | None = None,
        recovery: Recovery | None = None,
        store: TrajectoryStore | None = None,
        game_id: str = "unknown",
        offer_id: str | None = None,
        swipe_duration_ms: int = 300,
        reward_config: RewardConfig | None = None,
        transfer: TransferPolicy | None = None,
        # Self-healing (V2.3): эскалация при серии застреваний. Хук —
        # «планировщик/рестарт игры» (см. offer_runner); None → recovery.
        max_stall_steps: int = 5,
        stall_handler: Callable[[str, str], bool] | None = None,
        # Кооперативная остановка (V5, сервер): вызывается перед каждым шагом.
        should_stop: Callable[[], bool] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        now: Callable[[], float] = time.time,
    ) -> None:
        self._capturer = capturer
        self._ocr = ocr
        self._classifier = classifier
        self._driver = driver
        self._policy = dict(policy)
        self._reward = reward_detector
        self._detector = detector
        self._recovery = recovery
        self._store = store
        self._game_id = game_id
        self._offer_id = offer_id or f"offer-{int(now())}"
        self._swipe_duration_ms = swipe_duration_ms
        self._reward_config = reward_config or RewardConfig()
        self._transfer = transfer
        self._max_stall_steps = max_stall_steps
        self._stall_handler = stall_handler
        self._should_stop = should_stop
        self._sleep = sleep
        self._monotonic = monotonic
        self._now = now
        self._log = get_logger("planner.fsm")

    def _resolve_element(self, name: str) -> tuple[int, int] | None:
        if self._detector is None or not name:
            return None
        frame = self._capturer.capture()
        for element in self._detector.detect(frame):
            if element.name == name:
                return element.center
        return None

    def run(self, goal: str, *, max_steps: int, step_timeout_s: float) -> OfferResult:
        if max_steps < 1:
            return OfferResult(success=False, steps=0, final_state="", reason="max_steps < 1")
        started_at = self._now()
        steps: list[StepRecord] = []
        reason = "max_steps"
        final_state = ""
        # Self-healing (V2.3): серия шагов без смены состояния.
        stall_count = 0
        prev_state_name = ""

        try:
            for step in range(1, max_steps + 1):
                if self._should_stop is not None and self._should_stop():
                    reason = "cancelled"
                    self._log.warning("run_cancelled", step=step, steps=len(steps))
                    break
                step_started = self._monotonic()
                state: ScreenState | None = None
                action: Action | None = None
                outcome = "unknown"
                # Ошибки захвата/ввода не роняют агента: AdbError уходит
                # в recovery, после чего цикл продолжается.
                try:
                    frame = self._capturer.capture()
                    tokens = tuple(self._ocr.run(frame))
                    state = self._classifier.classify(frame, tokens)
                    final_state = state.name

                    reward = self._reward.check(tuple(t.text for t in tokens))
                    if reward is not None:
                        self._log.info(
                            "reward_detected",
                            step=step,
                            state=state.name,
                            reward=reward.text,
                        )
                        reason = "reward_detected"
                        break

                    # V2.2: универсальная политика (REWARD/AD) имеет приоритет
                    # над игровой; остальные состояния — делегируются игре.
                    action = (
                        self._transfer.action_for_state(state.name)
                        if self._transfer is not None
                        else None
                    )
                    if action is None:
                        action = self._policy.get(state.name)
                    if action is None:
                        reason = f"no_policy_for_state:{state.name}"
                        self._log.warning("no_policy", step=step, state=state.name)
                        break

                    outcome = self._execute(action, screen_size=(frame.width, frame.height))
                    if outcome == "finish":
                        reason = "policy_finish"
                        break

                    # Застревание: состояние не меняется и это не финал.
                    if state.name == prev_state_name:
                        stall_count += 1
                    else:
                        stall_count = 0
                    prev_state_name = state.name
                    if self._max_stall_steps > 0 and stall_count >= self._max_stall_steps:
                        heal_reason = self._heal(state.name, stall_count, steps)
                        if heal_reason is not None:
                            reason = heal_reason
                            break
                        stall_count = 0
                except AdbError as exc:
                    outcome = f"adb_error:{exc}"
                    action = None

                if outcome.startswith("adb_error"):
                    recovered = self._recovery is not None and self._recovery.recover(outcome)
                    if not recovered:
                        reason = outcome if self._recovery is not None else "adb_error_no_recovery"
                        break
                    outcome = f"{outcome}->recovered"

                if action is not None and state is not None:
                    record = StepRecord(
                        timestamp=self._now(),
                        state=state.name,
                        action=action,
                        outcome=outcome,
                        extra={
                            "confidence": f"{state.confidence:.2f}",
                            "step": str(step),
                            **(
                                {"canonical": canonical}
                                if (canonical := self._canonical(state.name)) is not None
                                else {}
                            ),
                        },
                    )
                    steps.append(record)
                    self._log.info(
                        "step",
                        step=step,
                        state=state.name,
                        action=action.kind.value,
                        outcome=outcome,
                    )
                else:
                    self._log.warning("step_error", step=step, outcome=outcome)

                elapsed = self._monotonic() - step_started
                if elapsed > step_timeout_s:
                    reason = f"step_timeout:{elapsed:.1f}s>{step_timeout_s}s"
                    self._log.warning("step_timeout", step=step, elapsed_s=round(elapsed, 2))
                    break
                # Небольшая пауза между шагами: кадр должен успеть смениться.
                self._sleep(0.5)
        finally:
            success = reason in {"reward_detected", "policy_finish"}
            # V2.1: обогащение траектории (награды, ids сессии/сборки/политики).
            session_id = uuid4().hex[:16]
            build = get_build_hash()
            policy_id = policy_version_of(self._policy)
            enriched = with_rewards(
                tuple(steps),
                self._reward_config,
                session_id=session_id,
                build_hash=build,
                policy_version=policy_id,
            )
            base = Trajectory(
                game_id=self._game_id,
                offer_id=self._offer_id,
                steps=enriched,
                started_at=started_at,
                finished_at=self._now(),
                success=success,
            )
            breakdown = reward_breakdown(base, self._reward_config)
            trajectory = Trajectory(
                game_id=base.game_id,
                offer_id=base.offer_id,
                steps=base.steps,
                started_at=base.started_at,
                finished_at=base.finished_at,
                success=base.success,
                schema_version=SCHEMA_VERSION,
                session_id=session_id,
                build_hash=build,
                policy_version=policy_id,
                total_reward=sum(breakdown.values()),
            )
            # Разбивка отдельными полями: ключ breakdown["success"] (бонус)
            # конфликтовал бы с булевым success= — поэтому бонус логируем
            # как success_bonus.
            self._log.info(
                "trajectory_reward",
                session_id=session_id,
                success=base.success,
                steps=breakdown.get("steps", 0.0),
                success_bonus=breakdown.get("success", 0.0),
                speed=breakdown.get("speed", 0.0),
                rush=breakdown.get("rush", 0.0),
                clean=breakdown.get("clean", 0.0),
                total=sum(breakdown.values()),
            )
            if self._store is not None:
                try:
                    self._store.save(trajectory)
                except OSError as exc:
                    self._log.error("trajectory_save_failed", error=str(exc))

        return OfferResult(
            success=reason in {"reward_detected", "policy_finish"},
            steps=len(steps),
            final_state=final_state,
            reason=reason,
        )

    def _canonical(self, raw_state: str) -> str | None:
        """Каноническое состояние через маппинг transfer (или None)."""
        if self._transfer is None or self._transfer.mapping is None:
            return None
        return self._transfer.mapping.canonical(raw_state).value

    def _heal(self, state_name: str, stalls: int, steps: list[StepRecord]) -> str | None:
        """Self-healing (V2.3): планировщик/рестарт игры → recovery.

        Возвращает причину завершения, если вылечиться не удалось.
        """
        escalation = f"stall:{stalls}x{state_name}"
        self._log.warning(
            "self_healing",
            reason=escalation,
            state=state_name,
            steps=len(steps),
            handler=self._stall_handler is not None,
        )
        healed = False
        if self._stall_handler is not None:
            healed = self._stall_handler(state_name, escalation)
        if not healed and self._recovery is not None:
            healed = self._recovery.recover(escalation)
        if healed:
            self._log.info("self_healing_done", reason=escalation)
            return None
        self._log.error("self_healing_failed", reason=escalation)
        return "self_healing_failed"

    def _execute(self, action: Action, *, screen_size: tuple[int, int] | None = None) -> str:
        """Выполнить действие; AdbError → исход adb_error:* (без падения)."""
        try:
            return execute_action(
                self._driver,
                action,
                wait=self._sleep,
                swipe_duration_ms=self._swipe_duration_ms,
                resolve_element=self._resolve_element if self._detector else None,
                screen_size=screen_size,
            )
        except AdbError as exc:
            return f"adb_error:{exc}"
        except ValueError as exc:
            return f"bad_action:{exc}"
