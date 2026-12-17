"""Канонические состояния и универсальная политика переноса (V2.2).

Маппинг сырых состояний классификатора → канонические лежит в
`data/registry/state_mapping/<game_id>.yaml` (общий для всех игр формат):

    states:
      MAIN_MENU: MENU
      BATTLE: COMBAT
      REWARD_SCREEN: REWARD
      # неизвестное слово → UNKNOWN (fallback)

Универсальная политика (`TransferPolicy`) действует только там, где переход
одинаков у ВСЕХ игр: REWARD → центр кнопки награды, AD → крестик закрытия
(справа сверху). Координаты берутся из `transfer:`-секции конфига игры —
в коде их нет. Остальные состояния → None: их ведёт игровая политика.

Метрика переноса (V2.2): success rate первых N сессий до/после —
`scripts/metrics_report.py --first-n N`.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import yaml

from gameagent.config import TransferConfig
from gameagent.models import Action, ActionKind, CanonicalState

DEFAULT_MAPPING_DIR = Path("data/registry/state_mapping")


class MappingError(RuntimeError):
    """Битый файл маппинга состояний."""


class StateMapping:
    """Сырое состояние классификатора → каноническое (fallback: UNKNOWN)."""

    def __init__(self, raw_to_canonical: Mapping[str, CanonicalState]) -> None:
        self._mapping = dict(raw_to_canonical)

    @classmethod
    def load(cls, path: Path | str) -> StateMapping:
        file_path = Path(path)
        try:
            data = yaml.safe_load(file_path.read_text(encoding="utf-8")) or {}
        except OSError as exc:
            raise MappingError(f"не удалось прочитать маппинг {file_path}: {exc}") from exc
        except yaml.YAMLError as exc:
            raise MappingError(f"битый YAML {file_path}: {exc}") from exc
        states = data.get("states")
        if not isinstance(states, dict):
            raise MappingError(f"{file_path}: нет секции states (dict)")
        mapping: dict[str, CanonicalState] = {}
        for raw, canonical in states.items():
            try:
                mapping[str(raw)] = CanonicalState(str(canonical))
            except ValueError as exc:
                raise MappingError(
                    f"{file_path}: неизвестное каноническое состояние {canonical!r}"
                ) from exc
        return cls(mapping)

    @classmethod
    def default_path(cls, game_id: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in game_id)
        return DEFAULT_MAPPING_DIR / f"{safe}.yaml"

    def canonical(self, raw: str) -> CanonicalState:
        return self._mapping.get(raw, CanonicalState.UNKNOWN)

    def __len__(self) -> int:
        return len(self._mapping)


class TransferPolicy:
    """Универсальная политика по каноническим состояниям (общая для игр)."""

    def __init__(self, config: TransferConfig, mapping: StateMapping | None = None) -> None:
        self._config = config
        self._mapping = mapping

    @property
    def mapping(self) -> StateMapping | None:
        return self._mapping

    def action_for(self, canonical: CanonicalState) -> Action | None:
        """Действие для канонического состояния или None (делегировать)."""
        if not self._config.enabled:
            return None
        if canonical == CanonicalState.REWARD and self._config.reward_button_center:
            return Action(
                kind=ActionKind.TAP_POINT,
                point=self._config.reward_button_center,
            )
        if canonical == CanonicalState.AD and self._config.ad_close_center:
            return Action(
                kind=ActionKind.TAP_POINT,
                point=self._config.ad_close_center,
            )
        return None

    def action_for_state(self, raw_state: str) -> Action | None:
        """То же, но по сырому имени состояния (через маппинг, если есть)."""
        if self._mapping is None:
            return None
        return self.action_for(self._mapping.canonical(raw_state))
