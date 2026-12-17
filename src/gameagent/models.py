"""Общие DTO, которые пересекают границы модулей perception/control/planner/learning.

Здесь лежат только данные и их сериализуемое представление; поведение
живёт в модулях и общается через Protocols (см. */interfaces.py).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

# Версия схемы траекторий (V2.1): растёт при несовместимых изменениях JSONL.
SCHEMA_VERSION = 2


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


class CanonicalState(StrEnum):
    """Канонические состояния экрана (V2.2): общий язык всех игр."""

    MENU = "MENU"
    COMBAT = "COMBAT"
    SHOP = "SHOP"
    REWARD = "REWARD"
    AD = "AD"
    LOADING = "LOADING"
    UNKNOWN = "UNKNOWN"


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
    """Один шаг траектории: состояние → действие → исход → награда (V2.1)."""

    timestamp: float
    state: str
    action: Action
    outcome: str
    extra: Mapping[str, str] = field(default_factory=dict)
    # --- V2.1, schema_version=2; default-значения хранят совместимость со v1 ---
    reward: float = 0.0
    session_id: str = ""
    build_hash: str = ""
    policy_version: str = ""


@dataclass(frozen=True, slots=True)
class Trajectory:
    """Полная сессия прохождения одного оффера (learning, M2/M4)."""

    game_id: str
    offer_id: str
    steps: tuple[StepRecord, ...]
    started_at: float
    finished_at: float | None
    success: bool
    # --- V2.1, schema_version=2 ---
    schema_version: int = SCHEMA_VERSION
    session_id: str = ""
    build_hash: str = ""
    policy_version: str = ""
    total_reward: float = 0.0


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


def action_to_dict(action: Action) -> dict[str, object]:
    """Стабильное dict-представление действия (JSONL, ключи слов, BC-словарь)."""
    return {
        "kind": action.kind.value,
        "target": action.target,
        "point": list(action.point) if action.point else None,
        "end_point": list(action.end_point) if action.end_point else None,
        "text": action.text,
        "duration_s": action.duration_s,
    }


def action_from_dict(data: Mapping[str, object]) -> Action:
    def _point(value: object) -> tuple[int, int] | None:
        if isinstance(value, (list, tuple)) and len(value) == 2:
            return (int(value[0]), int(value[1]))
        return None

    duration = data.get("duration_s")
    return Action(
        kind=ActionKind(str(data["kind"])),
        target=str(data["target"]) if data.get("target") is not None else None,
        point=_point(data.get("point")),
        end_point=_point(data.get("end_point")),
        text=str(data["text"]) if data.get("text") is not None else None,
        duration_s=float(duration) if isinstance(duration, (int, float)) else None,
    )


def action_key(action: Action) -> str:
    """Каноническая строка действия — для словаря BC и версии политики."""
    return json.dumps(action_to_dict(action), sort_keys=True, ensure_ascii=False)


def policy_version(policy: Mapping[str, Action]) -> str:
    """Детерминированная версия политики: sha256 от канонического JSON, 12 симв."""
    payload = json.dumps(
        {state: action_key(action) for state, action in sorted(policy.items())},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
