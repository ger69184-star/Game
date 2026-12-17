"""Низкоуровневый интерфейс ADB — общая инфраструктурная прослойка.

Реализация (subprocess поверх `adb`) приходит в M1; perception и control
зависят только от этого Protocol и не знают деталей запуска процессов.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable


class AdbError(RuntimeError):
    """Ошибка взаимодействия с ADB (нет устройства, таймаут, ненулевой код)."""


@runtime_checkable
class AdbClient(Protocol):
    """Минимальный контракт работы с одним подключённым устройством."""

    def is_connected(self) -> bool:
        """Устройство доступно и отвечает на `adb devices`."""
        ...

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        """Выполнить `adb shell <args...>` и вернуть stdout; таймаут обязателен."""
        ...

    def screencap(self) -> bytes:
        """Вернуть PNG-байты текущего экрана (`adb exec-out screencap -p`)."""
        ...
