"""Ввод через ADB и человекоподобная обёртка (M2)."""

from __future__ import annotations

import re
from collections.abc import Callable

from gameagent.control.interfaces import InputDriver, Jitter
from gameagent.device import AdbClient
from gameagent.logging_setup import get_logger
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


_log = get_logger("control.input")


def _in_bounds(point: tuple[int, int], screen: tuple[int, int] | None) -> bool:
    if screen is None:
        return True
    width, height = screen
    return 0 <= point[0] < width and 0 <= point[1] < height


def validate_action(
    action: Action,
    *,
    screen_size: tuple[int, int] | None = None,
    swipe_duration_ms: int = 300,
) -> str | None:
    """Валидация входа control (V2.3): None = ок, иначе — причина отказа.

    Проверяет: наличие координат, попадание в экран (если известен),
    время > 0, печатный текст. Нарушение НЕ роняет агента: вызывающая
    сторона логирует и не отправляет действие на устройство.
    """
    kind = action.kind
    if kind is ActionKind.TAP_POINT:
        if action.point is None:
            return "нет point"
        if not _in_bounds(action.point, screen_size):
            return f"точка {action.point} вне экрана {screen_size}"
        return None
    if kind is ActionKind.TAP_ELEMENT:
        if not action.target:
            return "нет target"
        return None
    if kind is ActionKind.SWIPE:
        if action.point is None or action.end_point is None:
            return "нет point/end_point"
        for point in (action.point, action.end_point):
            if not _in_bounds(point, screen_size):
                return f"свайп {action.point}->{action.end_point} вне экрана {screen_size}"
        if swipe_duration_ms <= 0:
            return f"duration_ms={swipe_duration_ms} <= 0"
        return None
    if kind is ActionKind.TYPE_TEXT:
        if not action.text:
            return "нет text"
        if not action.text.isprintable():
            return "text содержит непечатаемые символы"
        return None
    if kind is ActionKind.WAIT:
        if action.duration_s is not None and action.duration_s <= 0:
            return f"duration_s={action.duration_s} <= 0"
        return None
    if kind is ActionKind.FINISH:
        return None
    return f"неизвестный kind {kind}"


def execute_action(
    driver: InputDriver,
    action: Action,
    *,
    wait: Callable[[float], None],
    swipe_duration_ms: int = 300,
    resolve_element: Callable[[str], tuple[int, int] | None] | None = None,
    screen_size: tuple[int, int] | None = None,
) -> str:
    """Выполнить Action → строка-исход для лога (outcome).

    TAP_ELEMENT резолвится через resolve_element (детектор); None, если
    элемент не найден или детектор не подключён — это не падение, а исход.
    Невалидный вход (см. validate_action) логируется и не отправляется.
    """
    error = validate_action(action, screen_size=screen_size, swipe_duration_ms=swipe_duration_ms)
    if error is not None:
        _log.warning("action_invalid", kind=action.kind.value, reason=error)
        return f"bad_action:{error}"
    kind = action.kind
    if kind is ActionKind.TAP_POINT:
        assert action.point is not None
        driver.tap(*action.point)
        return "ok"
    if kind is ActionKind.TAP_ELEMENT:
        if resolve_element is None:
            return "element_detector_missing"
        center = resolve_element(action.target or "")
        if center is None:
            return "element_not_found"
        if not _in_bounds(center, screen_size):
            _log.warning("action_invalid", kind=kind.value, reason=f"центр {center} вне экрана")
            return f"bad_action:центр {center} вне экрана"
        driver.tap(*center)
        return "ok"
    if kind is ActionKind.SWIPE:
        assert action.point is not None and action.end_point is not None
        driver.swipe(
            action.point[0],
            action.point[1],
            action.end_point[0],
            action.end_point[1],
            swipe_duration_ms,
        )
        return "ok"
    if kind is ActionKind.TYPE_TEXT:
        assert action.text is not None
        driver.type_text(action.text)
        return "ok"
    if kind is ActionKind.WAIT:
        duration = action.duration_s if action.duration_s is not None else 1.0
        wait(duration)
        return "ok"
    if kind is ActionKind.FINISH:
        return "finish"
    return f"bad_action:неизвестный kind {kind}"
