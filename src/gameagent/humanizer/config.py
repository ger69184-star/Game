"""Конфиг humanizer: параметры в humanizer/config.yaml (V3, стартовые)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

DEFAULT_CONFIG_PATH = Path("humanizer/config.yaml")


class HumanizerConfig(BaseModel):
    """Параметры человекоподобного ввода; все значения — стартовые.

    Требуют калибровки реальными логами (scripts/calibrate_humanizer.py):
    медиана/σ задержек, размер цели, частоты промахов/«передумал».
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    seed: int | None = None

    delay_median_ms: float = Field(default=350.0, gt=0)
    delay_sigma: float = Field(default=0.55, gt=0)

    aiming_sigma_ratio: float = Field(default=0.15, ge=0)
    target_px: float = Field(default=120.0, gt=0)  # TODO(unknown): размер цели

    miss_rate: float = Field(default=0.015, ge=0, le=1)
    hesitation_rate: float = Field(default=0.03, ge=0, le=1)
    hesitation_delay_factor: float = Field(default=2.0, ge=1)

    active_hour_start: int = Field(default=8, ge=0, le=23)
    active_hour_end: int = Field(default=23, ge=0, le=24)
    night_delay_factor: float = Field(default=1.5, ge=1)
    fatigue_after_s: float = Field(default=1800.0, gt=0)
    fatigue_delay_factor: float = Field(default=1.3, ge=1)

    ks_alpha: float = Field(default=0.05, gt=0, lt=1)
    entropy_tolerance: float = Field(default=0.15, ge=0)
    ngram_min_overlap: float = Field(default=0.4, ge=0, le=1)


def load_humanizer_config(path: Path | str | None = None) -> HumanizerConfig:
    """Прочитать humanizer/config.yaml; отсутствует → стартовые значения.

    Путь по умолчанию — относительно рабочего каталога (корень репо).
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    if not config_path.is_file():
        return HumanizerConfig()
    data = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    return HumanizerConfig.model_validate(data)
