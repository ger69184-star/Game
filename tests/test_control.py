"""Юнит-тесты control: джиттер, ввод, детектор награды, recovery."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from gameagent.control.input import (
    AdbInputDriver,
    HumanizedInputDriver,
    escape_adb_text,
    execute_action,
)
from gameagent.control.jitter import GaussianJitter, NullJitter
from gameagent.control.recovery import DeviceRecovery
from gameagent.control.reward import OcrRewardDetector
from gameagent.device import AdbError
from gameagent.models import Action, ActionKind


class RecordingAdb:
    """AdbClient-фейк: записывает shell-вызовы."""

    def __init__(self, *, fail_taps: int = 0, connected: bool = True) -> None:
        self.calls: list[tuple[list[str], float]] = []
        self.connected = connected
        self.fail_taps = fail_taps
        self.connect_calls = 0

    def connect(self) -> None:
        self.connect_calls += 1

    def is_connected(self) -> bool:
        return self.connected

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        if args[:2] == ["input", "tap"] and self.fail_taps > 0:
            self.fail_taps -= 1
            raise AdbError("tap failed")
        self.calls.append((list(args), timeout_s))
        return ""

    def screencap(self) -> bytes:
        return b"\x89PNG\r\n\x1a\n" + b"\x00" * 16


# ------------------------------------------------------------------------ jitter


def test_gaussian_jitter_is_seeded_and_bounded() -> None:
    a = GaussianJitter(tap_jitter_px=6.0, seed=42)
    b = GaussianJitter(tap_jitter_px=6.0, seed=42)
    samples = [a.offset_xy(100, 200) for _ in range(50)]
    assert samples == [b.offset_xy(100, 200) for _ in range(50)]
    assert any(offset != (100, 200) for offset in samples), "джиттер не смещает"
    for x, y in samples:
        assert abs(x - 100) <= 30 and abs(y - 200) <= 30  # ~5σ


def test_gaussian_jitter_clamps_to_screen() -> None:
    jitter = GaussianJitter(tap_jitter_px=50.0, seed=7)
    for _ in range(100):
        x, y = jitter.offset_xy(0, 0)
        assert x >= 0 and y >= 0


def test_gaussian_jitter_delay_bounds() -> None:
    jitter = GaussianJitter(delay_jitter_ratio=0.25, seed=3)
    for _ in range(50):
        delay = jitter.delay_s(1.0)
        assert 0.75 <= delay <= 1.25
    assert jitter.delay_s(0.0) == 0.0


def test_gaussian_jitter_validates_params() -> None:
    with pytest.raises(ValueError):
        GaussianJitter(tap_jitter_px=-1)
    with pytest.raises(ValueError):
        GaussianJitter(delay_jitter_ratio=1.5)


def test_null_jitter_is_identity() -> None:
    jitter = NullJitter()
    assert jitter.offset_xy(5, 6) == (5, 6)
    assert jitter.delay_s(1.5) == 1.5


# ------------------------------------------------------------------------ input


def test_escape_adb_text() -> None:
    assert escape_adb_text("hello world") == "hello%sworld"
    assert escape_adb_text("a&b") == "a\\&b"
    assert escape_adb_text("it's (ok)") == "it\\'s%s\\(ok\\)"
    assert escape_adb_text("plain") == "plain"


def test_adb_input_driver_argv() -> None:
    adb = RecordingAdb()
    driver = AdbInputDriver(adb, command_timeout_s=7.0)

    driver.tap(10, 20)
    driver.swipe(1, 2, 3, 4, 250)
    driver.type_text("hi there")
    driver.key("KEYCODE_BACK")

    assert adb.calls[0] == (["input", "tap", "10", "20"], 7.0)
    assert adb.calls[1] == (["input", "swipe", "1", "2", "3", "4", "250"], 7.0)
    assert adb.calls[2] == (["input", "text", "hi%sthere"], 7.0)
    assert adb.calls[3] == (["input", "keyevent", "KEYCODE_BACK"], 7.0)


def test_adb_input_driver_rejects_bad_keycode() -> None:
    driver = AdbInputDriver(RecordingAdb())
    with pytest.raises(ValueError, match="keycode"):
        driver.key("bad key; rm -rf")


class FakeJitter:
    def offset_xy(self, x: int, y: int) -> tuple[int, int]:
        return x + 1, y + 1

    def delay_s(self, base_s: float) -> float:
        return base_s * 2


def test_humanized_driver_applies_jitter_and_delay() -> None:
    adb = RecordingAdb()
    slept: list[float] = []
    driver = HumanizedInputDriver(
        AdbInputDriver(adb),
        FakeJitter(),
        sleep=slept.append,
        post_delay_s=0.5,
    )
    driver.tap(10, 20)
    driver.wait(1.5)

    assert adb.calls[0][0] == ["input", "tap", "11", "21"]
    assert slept == [1.0, 1.5]  # delay_s(0.5)=1.0, wait без джиттера


def test_execute_action_variants() -> None:
    adb = RecordingAdb()
    slept: list[float] = []
    driver = HumanizedInputDriver(
        AdbInputDriver(adb), FakeJitter(), sleep=slept.append, post_delay_s=0.0
    )
    resolve_calls: list[str] = []

    def resolve(name: str) -> tuple[int, int] | None:
        resolve_calls.append(name)
        return (50, 60) if name == "play_btn" else None

    # TAP_POINT
    assert (
        execute_action(
            driver,
            Action(kind=ActionKind.TAP_POINT, point=(10, 20)),
            wait=slept.append,
        )
        == "ok"
    )
    assert adb.calls[-1][0] == ["input", "tap", "11", "21"]

    # TAP_ELEMENT: найден / не найден / нет детектора
    found = execute_action(
        driver,
        Action(kind=ActionKind.TAP_ELEMENT, target="play_btn"),
        wait=slept.append,
        resolve_element=resolve,
    )
    assert found == "ok" and resolve_calls[-1] == "play_btn"
    assert (
        execute_action(
            driver,
            Action(kind=ActionKind.TAP_ELEMENT, target="missing"),
            wait=slept.append,
            resolve_element=resolve,
        )
        == "element_not_found"
    )
    assert (
        execute_action(
            driver,
            Action(kind=ActionKind.TAP_ELEMENT, target="play_btn"),
            wait=slept.append,
            resolve_element=None,
        )
        == "element_detector_missing"
    )

    # SWIPE / TYPE_TEXT / WAIT / FINISH
    assert (
        execute_action(
            driver,
            Action(kind=ActionKind.SWIPE, point=(0, 0), end_point=(9, 9)),
            wait=slept.append,
            swipe_duration_ms=120,
        )
        == "ok"
    )
    assert adb.calls[-1][0][:1] == ["input"] and adb.calls[-1][0][1] == "swipe"
    assert (
        execute_action(
            driver,
            Action(kind=ActionKind.TYPE_TEXT, text="ok"),
            wait=slept.append,
        )
        == "ok"
    )
    waited: list[float] = []
    assert (
        execute_action(
            driver,
            Action(kind=ActionKind.WAIT, duration_s=2.0),
            wait=waited.append,
        )
        == "ok"
    )
    assert waited == [2.0]
    assert execute_action(driver, Action(kind=ActionKind.FINISH), wait=slept.append) == "finish"

    # bad actions
    assert execute_action(driver, Action(kind=ActionKind.TAP_POINT), wait=slept.append).startswith(
        "bad_action"
    )


# ----------------------------------------------------------------------- reward


def test_reward_detector_matches_case_insensitive() -> None:
    detector = OcrRewardDetector(["reward granted"], now=lambda: 99.0)
    event = detector.check(("some text", "REWARD GRANTED!"))
    assert event is not None
    assert event.timestamp == 99.0
    assert detector.check(("nothing",)) is None


def test_reward_detector_requires_keywords() -> None:
    with pytest.raises(ValueError):
        OcrRewardDetector([])


# ---------------------------------------------------------------------- recovery


class ScriptedAdb:
    """is_connected() становится True после N проверок (проверки идут по кругу)."""

    def __init__(self, checks_before_connected: int) -> None:
        self._checks_left = checks_before_connected
        self.connect_calls = 0

    def connect(self) -> None:
        self.connect_calls += 1

    def is_connected(self) -> bool:
        if self._checks_left > 0:
            self._checks_left -= 1
            return False
        return True

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        return ""

    def screencap(self) -> bytes:
        return b""


def test_recovery_connects_without_restart() -> None:
    adb = ScriptedAdb(checks_before_connected=0)
    slept: list[float] = []
    recovery = DeviceRecovery(adb, max_attempts=2, sleep=slept.append, monotonic=lambda: 0.0)
    assert recovery.recover("test") is True
    assert adb.connect_calls == 1


def test_recovery_restarts_emulator() -> None:
    adb = ScriptedAdb(checks_before_connected=1)  # первая проверка — ещё не подключён
    commands: list[tuple[Sequence[str], float]] = []
    clock = {"t": 0.0}

    def monotonic() -> float:
        clock["t"] += 0.5
        return clock["t"]

    def record_runner(argv: Sequence[str], timeout: float) -> int:
        commands.append((argv, timeout))
        return 0

    recovery = DeviceRecovery(
        adb,
        restart_command=["/bin/emu", "--restart"],
        restart_timeout_s=5.0,
        ready_timeout_s=10.0,
        max_attempts=2,
        command_runner=record_runner,
        sleep=lambda _s: None,
        monotonic=monotonic,
    )
    assert recovery.recover("crash") is True
    assert commands and tuple(commands[0][0]) == ("/bin/emu", "--restart")


def test_recovery_gives_up_after_attempts() -> None:
    adb = ScriptedAdb(checks_before_connected=10_000)
    recovery = DeviceRecovery(
        adb,
        max_attempts=2,
        ready_timeout_s=0.0,  # ждать некогда — цикл ожидания не запускается
        sleep=lambda _s: None,
        monotonic=lambda: 1_000.0,
        command_runner=lambda _argv, _timeout: 1,
    )
    assert recovery.recover("dead") is False


def test_recovery_survives_adb_errors() -> None:
    class BrokenAdb:
        def connect(self) -> None:
            raise AdbError("nope")

        def is_connected(self) -> bool:
            raise AdbError("nope")

        def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
            return ""

        def screencap(self) -> bytes:
            return b""

    recovery = DeviceRecovery(
        BrokenAdb(),
        max_attempts=1,
        ready_timeout_s=0.0,
        sleep=lambda _s: None,
        monotonic=lambda: 1_000.0,
    )
    assert recovery.recover("broken") is False  # не бросает исключение


# --- V2.3: валидация входа control ------------------------------------------


def test_validate_action_ok_and_bounds() -> None:
    from gameagent.control.input import validate_action

    inside = Action(kind=ActionKind.TAP_POINT, point=(10, 20))
    assert validate_action(inside, screen_size=(100, 100)) is None
    outside = Action(kind=ActionKind.TAP_POINT, point=(100, 20))
    assert validate_action(outside, screen_size=(100, 100)) is not None
    # Без известного экрана границы не проверяются.
    assert validate_action(outside) is None


def test_validate_action_time_and_text() -> None:
    from gameagent.control.input import validate_action

    bad_wait = Action(kind=ActionKind.WAIT, duration_s=0.0)
    assert validate_action(bad_wait) is not None
    negative = Action(kind=ActionKind.WAIT, duration_s=-2.0)
    assert validate_action(negative) is not None
    ok_wait = Action(kind=ActionKind.WAIT, duration_s=1.5)
    assert validate_action(ok_wait) is None

    empty = Action(kind=ActionKind.TYPE_TEXT, text="")
    assert validate_action(empty) is not None
    control_chars = Action(kind=ActionKind.TYPE_TEXT, text="hi\nthere")
    assert validate_action(control_chars) is not None
    printable = Action(kind=ActionKind.TYPE_TEXT, text="hello world")
    assert validate_action(printable) is None


def test_execute_action_does_not_send_invalid() -> None:
    """Выход за границы: лог + bad_action, driver не вызывается."""
    from gameagent.control.input import execute_action

    calls: list[tuple[int, int]] = []

    class _Driver:
        def tap(self, x: int, y: int) -> None:
            calls.append((x, y))

        def swipe(self, *args: object) -> None:
            raise AssertionError("не должно отправляться")

        def type_text(self, text: str) -> None:
            raise AssertionError("не должно отправляться")

        def key(self, keycode: str) -> None:
            raise AssertionError("не должно отправляться")

    outcome = execute_action(
        _Driver(),
        Action(kind=ActionKind.TAP_POINT, point=(500, 500)),
        wait=lambda _s: None,
        screen_size=(100, 100),
    )
    assert outcome.startswith("bad_action:")
    assert calls == []


def test_execute_action_rejects_non_printable_text() -> None:
    from gameagent.control.input import execute_action

    class _Driver:
        def tap(self, x: int, y: int) -> None:
            pass

        def swipe(self, *args: object) -> None:
            pass

        def type_text(self, text: str) -> None:
            raise AssertionError("не должно отправляться")

        def key(self, keycode: str) -> None:
            pass

    outcome = execute_action(
        _Driver(),
        Action(kind=ActionKind.TYPE_TEXT, text="a\tb"),
        wait=lambda _s: None,
    )
    assert outcome.startswith("bad_action:")
