"""Ввод через ADB и человекоподобная обёртка (M2)."""

from __future__ import annotations

import re
from collections.abc import Callable

from gameagent.control.interfaces import InputDriver, Jitter
from gameagent.device import AdbClient
from gameagent.models import Action, ActionKind

# Символы, опасные для device shell в `adb shell input text ...`.
_SHELL_SPECIALS = set("&|;<>()$`\\\"'*?[]{}#!~")


def escape_adb_text(text: str) -> str:
    """Экранировать текст для `adb input text`: пробелы → %s, спецсимволы — \\.

    Проверяется юнит-тестами; корректность на конкретной прошивке — emu-тестом.
    """
    escaped: list[str] = []
    for char in text:
        if char == " ":
            escaped.append("%s")
        elif char in _SHELL_SPECIALS:
            escaped.append("\\" + char)
        else:
            escaped.append(char)
    return "".join(escaped)


class AdbInputDriver:
    """InputDriver: сырые `adb shell input ...` через AdbClient."""

    def __init__(self, adb: AdbClient, *, command_timeout_s: float = 30.0) -> None:
        self._adb = adb
        self._timeout = command_timeout_s

    def tap(self, x: int, y: int) -> None:
        self._adb.shell(["input", "tap", str(int(x)), str(int(y))], timeout_s=self._timeout)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        self._adb.shell(
            [
                "input",
                "swipe",
                str(int(x1)),
                str(int(y1)),
                str(int(x2)),
                str(int(y2)),
                str(int(duration_ms)),
            ],
            timeout_s=self._timeout,
        )

    def type_text(self, text: str) -> None:
        self._adb.shell(
            ["input", "text", escape_adb_text(text)],
            timeout_s=self._timeout,
        )

    def key(self, keycode: str) -> None:
        if not re.fullmatch(r"(KEYCODE_)?[A-Z0-9_]+", keycode):
            raise ValueError(f"недопустимый keycode: {keycode!r}")
        self._adb.shell(["input", "keyevent", keycode], timeout_s=self._timeout)


class HumanizedInputDriver:
    """InputDriver с джиттером координат и задержками (против детекции ботов).

    Детерминированность для тестов: jitter и sleep подменяются.
    """

    def __init__(
        self,
        inner: AdbInputDriver,
        jitter: Jitter,
        *,
        sleep: Callable[[float], None],
        post_delay_s: float = 0.3,
    ) -> None:
        self._inner = inner
        self._jitter = jitter
        self._sleep = sleep
        self._post_delay = post_delay_s

    def wait(self, seconds: float) -> None:
        self._sleep(seconds)

    def tap(self, x: int, y: int) -> None:
        jx, jy = self._jitter.offset_xy(x, y)
        self._inner.tap(jx, jy)
        self._sleep(self._jitter.delay_s(self._post_delay))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        jx1, jy1 = self._jitter.offset_xy(x1, y1)
        jx2, jy2 = self._jitter.offset_xy(x2, y2)
        self._inner.swipe(jx1, jy1, jx2, jy2, duration_ms)
        self._sleep(self._jitter.delay_s(self._post_delay))

    def type_text(self, text: str) -> None:
        self._inner.type_text(text)
        self._sleep(self._jitter.delay_s(self._post_delay))

    def key(self, keycode: str) -> None:
        self._inner.key(keycode)
        self._sleep(self._jitter.delay_s(self._post_delay))


def execute_action(
    driver: InputDriver,
    action: Action,
    *,
    wait: Callable[[float], None],
    swipe_duration_ms: int = 300,
    resolve_element: Callable[[str], tuple[int, int] | None] | None = None,
) -> str:
    """Выполнить Action → строка-исход для лога (outcome).

    TAP_ELEMENT резолвится через resolve_element (детектор); None, если
    элемент не найден или детектор не подключён — это не падение, а исход.
    """
    kind = action.kind
    if kind is ActionKind.TAP_POINT:
        if action.point is None:
            return "bad_action:нет point"
        driver.tap(*action.point)
        return "ok"
    if kind is ActionKind.TAP_ELEMENT:
        if resolve_element is None:
            return "element_detector_missing"
        center = resolve_element(action.target or "")
        if center is None:
            return "element_not_found"
        driver.tap(*center)
        return "ok"
    if kind is ActionKind.SWIPE:
        if action.point is None or action.end_point is None:
            return "bad_action:нет point/end_point"
        driver.swipe(
            action.point[0],
            action.point[1],
            action.end_point[0],
            action.end_point[1],
            swipe_duration_ms,
        )
        return "ok"
    if kind is ActionKind.TYPE_TEXT:
        if not action.text:
            return "bad_action:нет text"
        driver.type_text(action.text)
        return "ok"
    if kind is ActionKind.WAIT:
        duration = action.duration_s if action.duration_s is not None else 1.0
        wait(duration)
        return "ok"
    if kind is ActionKind.FINISH:
        return "finish"
    return f"bad_action:неизвестный kind {kind}"
