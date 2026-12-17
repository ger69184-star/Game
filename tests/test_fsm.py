"""Юнит-тесты FSM-исполнителя: сквозные сценарии на фейках, без эмулятора."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import cast

from gameagent.control.interfaces import InputDriver, Recovery, RewardDetector
from gameagent.control.reward import OcrRewardDetector
from gameagent.device import AdbError
from gameagent.learning.interfaces import TrajectoryStore
from gameagent.models import (
    Action,
    ActionKind,
    Frame,
    OcrToken,
    Trajectory,
)
from gameagent.perception.classifier import RuleStateClassifier
from gameagent.perception.interfaces import ElementDetector, OcrEngine, ScreenCapturer
from gameagent.planner.fsm import FsmOfferExecutor

MENU_POLICY = {"menu": Action(kind=ActionKind.TAP_POINT, point=(100, 200))}
_KEYWORDS = {"menu": ("play",)}


class FakeCapturer:
    def capture(self) -> Frame:
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        return Frame(png_bytes=png, width=1080, height=1920, timestamp=1.0)


class QueueOcr:
    """Отдаёт заранее заданные партии токенов; последняя повторяется."""

    def __init__(self, batches: list[list[OcrToken]]) -> None:
        self._batches = batches
        self._index = 0

    def run(self, frame: Frame) -> Sequence[OcrToken]:
        batch = self._batches[min(self._index, len(self._batches) - 1)]
        self._index += 1
        return batch


class FakeDriver:
    def __init__(self, fail_taps: int = 0) -> None:
        self.taps: list[tuple[int, int]] = []
        self.swipes: list[tuple[int, int, int, int, int]] = []
        self.typed: list[str] = []
        self.keys: list[str] = []
        self._fail_taps = fail_taps

    def tap(self, x: int, y: int) -> None:
        if self._fail_taps > 0:
            self._fail_taps -= 1
            raise AdbError("tap exploded")
        self.taps.append((x, y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        self.swipes.append((x1, y1, x2, y2, duration_ms))

    def type_text(self, text: str) -> None:
        self.typed.append(text)

    def key(self, keycode: str) -> None:
        self.keys.append(keycode)


class FakeStore:
    def __init__(self) -> None:
        self.saved: list[Trajectory] = []

    def save(self, trajectory: Trajectory) -> None:
        self.saved.append(trajectory)

    def list(self, *, game_id: str | None = None, limit: int = 100) -> Sequence[Trajectory]:
        return ()


class FakeRecovery:
    def __init__(self, result: bool) -> None:
        self.result = result
        self.calls: list[str] = []

    def recover(self, reason: str) -> bool:
        self.calls.append(reason)
        return self.result


def _tokens(*texts: str) -> list[OcrToken]:
    return [OcrToken(text=text, confidence=0.9, bbox=(0, 0, 1, 1)) for text in texts]


def _executor(
    *,
    ocr: OcrEngine,
    driver: InputDriver,
    policy: dict[str, Action],
    store: TrajectoryStore | None = None,
    reward: RewardDetector | None = None,
    detector: ElementDetector | None = None,
    recovery: Recovery | None = None,
    monotonic_step: float = 0.01,
    max_stall_steps: int = 5,
    stall_handler: Callable[[str, str], bool] | None = None,
) -> FsmOfferExecutor:
    clock = {"t": 0.0}

    def monotonic() -> float:
        clock["t"] += monotonic_step
        return clock["t"]

    return FsmOfferExecutor(
        capturer=cast(ScreenCapturer, FakeCapturer()),
        ocr=ocr,
        classifier=RuleStateClassifier(_KEYWORDS, default_state="menu"),
        driver=driver,
        policy=policy,
        reward_detector=reward
        if reward is not None
        else OcrRewardDetector(["reward granted"], now=lambda: 5.0),
        detector=detector,
        recovery=recovery,
        store=store,
        game_id="testgame",
        offer_id="offer-1",
        max_stall_steps=max_stall_steps,
        stall_handler=stall_handler,
        sleep=lambda _s: None,
        monotonic=monotonic,
        now=lambda: 1000.0,
    )


def test_fsm_success_via_reward() -> None:
    ocr = QueueOcr([_tokens("Play"), _tokens("Play"), _tokens("Reward granted")])
    driver = FakeDriver()
    store = FakeStore()
    executor = _executor(ocr=ocr, driver=cast(InputDriver, driver), policy=MENU_POLICY, store=store)

    result = executor.run("дойти до completed", max_steps=10, step_timeout_s=60.0)

    assert result.success is True
    assert result.reason == "reward_detected"
    assert result.final_state == "menu"
    assert result.steps == 2
    assert len(driver.taps) == 2
    assert driver.taps[0] == (100, 200)

    assert len(store.saved) == 1
    trajectory = store.saved[0]
    assert trajectory.success is True
    assert trajectory.game_id == "testgame"
    assert [step.state for step in trajectory.steps] == ["menu", "menu"]
    assert all(step.outcome == "ok" for step in trajectory.steps)


def test_fsm_logs_trajectory_reward() -> None:
    """Наблюдаемость V5: в лог попадает разбивка trajectory_reward."""

    class Recorder:
        def __init__(self) -> None:
            self.events: list[tuple[str, dict[str, object]]] = []

        def info(self, event: str, **fields: object) -> None:
            self.events.append((event, fields))

        def warning(self, event: str, **fields: object) -> None:
            self.events.append((event, fields))

        def error(self, event: str, **fields: object) -> None:
            self.events.append((event, fields))

    ocr = QueueOcr([_tokens("Play"), _tokens("Play"), _tokens("Reward granted")])
    executor = _executor(
        ocr=ocr, driver=cast(InputDriver, FakeDriver()), policy=MENU_POLICY, store=FakeStore()
    )
    recorder = Recorder()
    executor._log = recorder  # type: ignore[assignment]  # подмена бэкенда логирования

    result = executor.run("дойти до completed", max_steps=10, step_timeout_s=60.0)

    assert result.success is True
    events = [fields for event, fields in recorder.events if event == "trajectory_reward"]
    assert events, "нет лога trajectory_reward"
    fields = events[-1]
    assert fields["success"] is True
    assert fields["success_bonus"] == 2.0  # анти-«гонка на скорость»: бонус результата
    assert fields["clean"] == 1.0  # чистый проход (без ошибок/залипаний)
    # фейки мгновенны (<60 c) → мгновенный проход получает штраф, а не бонус
    assert fields["rush"] == -1.0
    assert fields["speed"] == 0.0
    assert fields["total"] == 2.0


def test_fsm_stops_when_policy_missing() -> None:
    executor = _executor(
        ocr=QueueOcr([_tokens("whatever")]),
        driver=cast(InputDriver, FakeDriver()),
        policy={},  # FSM не знает, что делать
        store=FakeStore(),
    )
    result = executor.run("goal", max_steps=5, step_timeout_s=60.0)
    assert result.success is False
    assert result.reason.startswith("no_policy_for_state:")
    assert result.steps == 0


def test_fsm_respects_max_steps() -> None:
    store = FakeStore()
    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, FakeDriver()),
        policy=MENU_POLICY,
        store=store,
    )
    result = executor.run("goal", max_steps=3, step_timeout_s=60.0)
    assert result.success is False
    assert result.reason == "max_steps"
    assert result.steps == 3
    assert store.saved[0].success is False


def test_fsm_finish_action_completes() -> None:
    policy = {"menu": Action(kind=ActionKind.FINISH)}
    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, FakeDriver()),
        policy=policy,
        store=FakeStore(),
    )
    result = executor.run("goal", max_steps=5, step_timeout_s=60.0)
    assert result.success is True
    assert result.reason == "policy_finish"


def test_fsm_recovers_from_input_error() -> None:
    driver = FakeDriver(fail_taps=1)
    recovery = FakeRecovery(result=True)
    ocr = QueueOcr([_tokens("Play"), _tokens("Play"), _tokens("Reward granted")])
    executor = _executor(
        ocr=ocr,
        driver=cast(InputDriver, driver),
        policy=MENU_POLICY,
        store=FakeStore(),
        recovery=recovery,
    )
    result = executor.run("goal", max_steps=10, step_timeout_s=60.0)
    assert result.success is True
    assert recovery.calls and recovery.calls[0].startswith("adb_error")
    # первый тап упал (не записан), после recovery успешен один, затем награда
    assert driver.taps == [(100, 200)]


def test_fsm_aborts_when_recovery_fails() -> None:
    driver = FakeDriver(fail_taps=100)
    recovery = FakeRecovery(result=False)
    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, driver),
        policy=MENU_POLICY,
        store=FakeStore(),
        recovery=recovery,
    )
    result = executor.run("goal", max_steps=5, step_timeout_s=60.0)
    assert result.success is False
    assert result.reason.startswith("adb_error")
    assert len(recovery.calls) == 1


def test_fsm_aborts_without_recovery_on_adb_error() -> None:
    driver = FakeDriver(fail_taps=100)
    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, driver),
        policy=MENU_POLICY,
        store=FakeStore(),
        recovery=None,
    )
    result = executor.run("goal", max_steps=5, step_timeout_s=60.0)
    assert result.success is False
    assert result.reason == "adb_error_no_recovery"


def test_fsm_step_timeout() -> None:
    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, FakeDriver()),
        policy=MENU_POLICY,
        store=FakeStore(),
        monotonic_step=10.0,  # каждый вызов «съедает» 10 секунд
    )
    result = executor.run("goal", max_steps=5, step_timeout_s=1.0)
    assert result.success is False
    assert result.reason.startswith("step_timeout")
    assert result.steps == 1


def test_fsm_rejects_bad_max_steps() -> None:
    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, FakeDriver()),
        policy=MENU_POLICY,
    )
    result = executor.run("goal", max_steps=0, step_timeout_s=1.0)
    assert result.success is False
    assert result.reason == "max_steps < 1"


# --- V2.3: self-healing FSM при серии застреваний ---------------------------


def test_self_healing_calls_handler_on_stalls() -> None:
    """Состояние замирает → хук (рестарт игры) вызывается, цикл продолжает."""
    driver = FakeDriver()
    healed: list[str] = []

    def handler(state: str, escalation: str) -> bool:
        healed.append(f"{state}:{escalation}")
        return True

    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),  # состояние всегда menu
        driver=cast(InputDriver, driver),
        policy=MENU_POLICY,
        store=FakeStore(),
        max_stall_steps=2,
        stall_handler=handler,
    )
    result = executor.run("goal", max_steps=4, step_timeout_s=60.0)
    assert healed, "хук self-healing должен вызваться"
    assert healed[0].startswith("menu:stall:2x")
    assert result.reason == "max_steps"  # вылечились и доработали до лимита


def test_self_healing_fails_without_any_recovery() -> None:
    """Ни хука, ни recovery → честный self_healing_failed с логом причины."""
    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, FakeDriver()),
        policy=MENU_POLICY,
        store=FakeStore(),
        recovery=None,
        max_stall_steps=2,
        stall_handler=lambda _state, _escalation: False,
    )
    result = executor.run("goal", max_steps=6, step_timeout_s=60.0)
    assert result.success is False
    assert result.reason == "self_healing_failed"


def test_self_healing_disabled_with_zero() -> None:
    healed: list[str] = []

    def handler(state: str, escalation: str) -> bool:
        del escalation
        healed.append(state)
        return True

    executor = _executor(
        ocr=QueueOcr([_tokens("Play")]),
        driver=cast(InputDriver, FakeDriver()),
        policy=MENU_POLICY,
        store=FakeStore(),
        max_stall_steps=0,
        stall_handler=handler,
    )
    result = executor.run("goal", max_steps=6, step_timeout_s=60.0)
    assert healed == []
    assert result.reason == "max_steps"
