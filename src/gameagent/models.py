"""Общие DTO, которые пересекают границы модулей perception/control/planner/learning.

Здесь лежат только данные и их сериализуемое представление; поведение
живёт в модулях и общается через Protocols (см. */interfaces.py).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class Frame:
    """Один кадр экрана: PNG-байты + метаданные."""

    png_bytes: bytes
    width: int
    height: int
    timestamp: float  # epoch seconds, UTC


@dataclass(frozen=True, slots=True)
class OcrToken:
    """Токен, распознанный OCR-движком."""

    text: str
    confidence: float
    # left, top, right, bottom — экранные координаты в пикселях
    bbox: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class UiElement:
    """UI-элемент, найденный детектором (шаблоны OpenCV в M1, YOLO — в M4)."""

    name: str
    bbox: tuple[int, int, int, int]
    score: float

    @property
    def center(self) -> tuple[int, int]:
        left, top, right, bottom = self.bbox
        return (left + right) // 2, (top + bottom) // 2


@dataclass(frozen=True, slots=True)
class ScreenState:
    """Классифицированное состояние экрана (меню, бой, магазин, ...)."""

    name: str
    confidence: float
    tokens: tuple[OcrToken, ...] = ()
    frame_timestamp: float = 0.0


class ActionKind(StrEnum):
    """Типы действий, которые умеет планировщик/FSM (M2/M3)."""

    TAP_ELEMENT = "tap_element"  # тап по найденному элементу (target = имя)
    TAP_POINT = "tap_point"  # тап по точке из конфига/детектора (point)
    SWIPE = "swipe"
    TYPE_TEXT = "type_text"
    WAIT = "wait"
    FINISH = "finish"  # оффер завершён


@dataclass(frozen=True, slots=True)
class Action:
    """Действие верхнего уровня: координаты резолвит control, не планировщик."""

    kind: ActionKind
    target: str | None = None  # имя UI-элемента или ключ из конфига игры
    point: tuple[int, int] | None = None  # только из конфига/детектора, не из кода
    end_point: tuple[int, int] | None = None  # SWIPE: конец движения
    text: str | None = None
    duration_s: float | None = None


@dataclass(frozen=True, slots=True)
class StepRecord:
    """Один шаг траектории: состояние → действие → исход (M2, JSONL)."""

    timestamp: float
    state: str
    action: Action
    outcome: str
    extra: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Trajectory:
    """Полная сессия прохождения одного оффера (learning, M2/M4)."""

    game_id: str
    offer_id: str
    steps: tuple[StepRecord, ...]
    started_at: float
    finished_at: float | None
    success: bool


@dataclass(frozen=True, slots=True)
class RewardEvent:
    """Факт получения награды, пойманный детектором по OCR (M2)."""

    text: str
    timestamp: float
    offer_id: str | None = None


@dataclass(frozen=True, slots=True)
class OfferResult:
    """Итог прохождения оффера, возвращается исполнителем (planner)."""

    success: bool
    steps: int
    final_state: str
    reason: str
