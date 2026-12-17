"""control — ввод через ADB: tap/swipe/text, человекоподобный джиттер.

Реализация приходит в M2 (ввод через gameagent.device.AdbClient);
здесь — контракты и данные для наград детектора (M2).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from gameagent.models import RewardEvent

__all__ = [
    "InputDriver",
    "Jitter",
    "Recovery",
    "RewardDetector",
]


@runtime_checkable
class Recovery(Protocol):
    """Возвращает устройство в рабочее состояние; никогда не бросает исключений."""

    def recover(self, reason: str) -> bool:
        """True — устройство снова доступно, False — сдались."""
        ...


@runtime_checkable
class InputDriver(Protocol):
    """Отправка ввода на устройство; координаты уже «человеческие» (с джиттером)."""

    def tap(self, x: int, y: int) -> None: ...

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None: ...

    def type_text(self, text: str) -> None: ...

    def key(self, keycode: str) -> None:
        """Нажатие системной клавиши по коду ADB (например, KEYCODE_BACK)."""
        ...


@runtime_checkable
class Jitter(Protocol):
    """Человекоподобный разброс координат и задержек (против детекции ботов)."""

    def offset_xy(self, x: int, y: int) -> tuple[int, int]: ...

    def delay_s(self, base_s: float) -> float:
        """Вернуть задержку рядом с base_s, но не равную ей (см. реализацию M2)."""
        ...


@runtime_checkable
class RewardDetector(Protocol):
    """Ловит «Reward granted»/аналоги по OCR и подтверждает завершение оффера (M2)."""

    def check(self, texts: tuple[str, ...]) -> RewardEvent | None: ...
