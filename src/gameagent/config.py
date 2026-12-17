"""Загрузка конфигурации: YAML-файл + переопределения через GAMEAGENT_* env.

Правила:
- структура описана в pydantic-моделях ниже; неизвестные ключи в YAML
  запрещены (extra="forbid") — опечатки падают сразу;
- переменные окружения вида GAMEAGENT_<СЕКЦИЯ>_<ПОЛЕ> переопределяют
  поля (секции — одиночные слова: adb, capture, ocr, llm, logging, game);
- неизвестные GAMEAGENT_* переменные ИГНОРИРУЮТСЯ — в них могут храниться
  секреты вида GAMEAGENT_LLM_API_KEY, которые не являются полями конфига;
- пустые значения env игнорируются; строки для tuple-полей режутся по запятой
  (GAMEAGENT_OCR_LANGUAGES="ru,en").
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, get_args, get_origin

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from gameagent.models import Action, ActionKind

ENV_PREFIX = "GAMEAGENT_"
DEFAULT_CONFIG_PATH = Path("configs/default.yaml")


class ConfigError(RuntimeError):
    """Ошибка загрузки или валидации конфигурации."""


class AdbConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executable: str = "adb"
    serial: str | None = None
    # Адрес подключения эмулятора, например "127.0.0.1:5555" (BlueStacks:
    # включить Android Debug Bridge в настройках).
    # TODO(unknown): точный адрес/порт ADB BlueStacks — проверить на машине.
    address: str | None = None
    connect_timeout_s: float = Field(default=10.0, gt=0)
    command_timeout_s: float = Field(default=30.0, gt=0)


class CaptureConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backend: Literal["screencap", "minicap"] = "screencap"
    interval_s: float = Field(default=1.0, gt=0)
    output_dir: Path = Path("logs/frames")


class OcrConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine: Literal["paddle", "tesseract"] = "paddle"
    languages: tuple[str, ...] = ("en",)
    min_confidence: float = Field(default=0.5, ge=0, le=1)
    # Правила парсинга OCR-текста в числа/кнопки/статусы.
    # Переопределяются в configs/<game>.yaml под конкретную игру.
    button_keywords: tuple[str, ...] = (
        "play",
        "claim",
        "continue",
        "next",
        "start",
        "collect",
        "watch",
        "ok",
    )
    status_keywords: tuple[str, ...] = (
        "reward granted",
        "completed",
        "victory",
        "level complete",
        "level up",
        "defeat",
        "failed",
    )


class LlmConfig(BaseModel):
    """Секция M3; api_key читается из env с именем api_key_env, не из YAML."""

    model_config = ConfigDict(extra="forbid")

    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    api_key_env: str = "GAMEAGENT_LLM_API_KEY"
    timeout_s: float = Field(default=60.0, gt=0)


class LoggingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    directory: Path = Path("logs")
    json_logs: bool = True


class ControlConfig(BaseModel):
    """Параметры человекоподобного ввода (M2: джиттер и задержки)."""

    model_config = ConfigDict(extra="forbid")

    tap_jitter_px: float = Field(default=6.0, ge=0)  # σ гауссова смещения тапа
    delay_jitter_ratio: float = Field(default=0.25, ge=0, lt=1)  # пауза ± ratio
    post_tap_delay_s: float = Field(default=0.3, ge=0)
    command_timeout_s: float = Field(default=30.0, gt=0)
    swipe_duration_ms: int = Field(default=300, gt=0)
    # Self-healing FSM (V2.3): подряд идущих «залипших» шагов до эскалации
    # (планировщик M3 → рестарт игры через recovery). 0 — выключено.
    max_stall_steps: int = Field(default=5, ge=0)


class EmulatorConfig(BaseModel):
    """Перезапуск эмулятора при падениях (M2: recovery)."""

    model_config = ConfigDict(extra="forbid")

    # Команда запуска эмулятора на ПК, аргументы — список.
    # TODO(unknown): реальная команда запуска/перезапуска BlueStacks 5.
    restart_command: tuple[str, ...] | None = None
    restart_timeout_s: float = Field(default=60.0, gt=0)
    ready_timeout_s: float = Field(default=60.0, gt=0)


class ActionSpec(BaseModel):
    """Действие из game.policy (YAML) → models.Action через to_action()."""

    model_config = ConfigDict(extra="forbid")

    kind: ActionKind
    target: str | None = None  # TAP_ELEMENT: имя элемента из детектора
    point: tuple[int, int] | None = None
    end_point: tuple[int, int] | None = None  # SWIPE: конец движения
    text: str | None = None  # TYPE_TEXT
    duration_s: float | None = Field(default=None, gt=0)  # WAIT

    @model_validator(mode="after")
    def _check_kind_requirements(self) -> ActionSpec:
        if self.kind is ActionKind.TAP_ELEMENT and not self.target:
            raise ValueError("TAP_ELEMENT требует target")
        if self.kind is ActionKind.TAP_POINT and self.point is None:
            raise ValueError("TAP_POINT требует point")
        if self.kind is ActionKind.SWIPE and (self.point is None or self.end_point is None):
            raise ValueError("SWIPE требует point и end_point")
        if self.kind is ActionKind.TYPE_TEXT and not self.text:
            raise ValueError("TYPE_TEXT требует text")
        if self.kind is ActionKind.WAIT and self.duration_s is None:
            raise ValueError("WAIT требует duration_s")
        return self

    def to_action(self) -> Action:
        return Action(
            kind=self.kind,
            target=self.target,
            point=self.point,
            end_point=self.end_point,
            text=self.text,
            duration_s=self.duration_s,
        )


class GameConfig(BaseModel):
    """Целевая игра; заполняется в configs/<game>.yaml, начиная с M1."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    package: str | None = None
    offer_goal: str = ""
    states: tuple[str, ...] = ()
    # Ключевые слова OCR для rule-based классификатора состояний (M1):
    # состояние → слова, наличие которых в тексте кадра на него указывает.
    state_keywords: dict[str, tuple[str, ...]] = {}
    # Детерминированная политика FSM (M2): состояние → действие.
    policy: dict[str, ActionSpec] = {}
    # Фразы, по которым детектор награды считает оффер завершённым (M2).
    reward_keywords: tuple[str, ...] = (
        "reward granted",
        "rewarded",
        "congratulations",
    )

    @model_validator(mode="after")
    def _check_states(self) -> GameConfig:
        if any(not state.strip() for state in self.states):
            raise ValueError("game.states не должен содержать пустых строк")
        if len(set(self.states)) != len(self.states):
            raise ValueError("game.states не должен содержать дубликатов")
        for source in (self.state_keywords, self.policy):
            unknown = [key for key in source if key not in self.states]
            if unknown:
                raise ValueError(f"game: состояния {unknown} отсутствуют в game.states")
        return self


class TransportConfig(BaseModel):
    """Выбор транспорта к устройству (V4, см. control/transport.py)."""

    model_config = ConfigDict(extra="forbid")

    # local_adb — subprocess к ПК-эмулятору; network_adb — adb over TCP
    # (телефон-хост); shizuku — команды через Shizuku (без ПК).
    type: Literal["local_adb", "network_adb", "shizuku"] = "local_adb"
    # Аргументы запуска Shizuku-раннера; null — TODO(unknown) до проверки
    # реального CLI на устройстве (см. ShizukuTransport.from_config).
    shizuku_command: tuple[str, ...] | None = None


class RewardConfig(BaseModel):
    """Награды агента (V2.1/V5): все значения — в конфиге.

    Философия поощрения (анти-«гонка на скорость», docs/algorithms/reward.md):
    главное — ЗАВЕРШИТЬ оффер и сделать это ЧИСТО; скорость поощряется
    только внутри разумной полосы, а подозрительно быстрый проход штрафуется.
    """

    model_config = ConfigDict(extra="forbid")

    progress: float = 1.0  # + за прогресс по офферу
    timeout: float = -1.0  # - за таймаут
    neutral: float = 0.0  # нейтральный шаг
    # Главное поощрение: успешное завершение (а не скорость).
    success_bonus: float = 2.0
    # Скорость — ТОЛЬКО в полосе [speed_min_s, speed_bonus_threshold_s]:
    speed_bonus: float = 0.5
    speed_bonus_threshold_s: float = Field(default=120.0, gt=0)
    speed_min_s: float = Field(default=60.0, gt=0)  # быстрее — «подозрительно»
    # Ниже speed_min_s: бонуса нет + штраф (анти-оптимизация чисто на время).
    rush_penalty: float = -1.0
    # Поощрение за качество: успешный проход без ошибок ввода/залипаний.
    clean_run_bonus: float = 1.0
    # Состояния, считающиеся прогрессом (заполняется в configs/<game>.yaml).
    progress_states: tuple[str, ...] = ()


class TransferConfig(BaseModel):
    """Канонические состояния и универсальная политика (V2.2).

    Координаты кнопок живут ТОЛЬКО в configs/<game>.yaml — в коде их нет.
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    # Центр кнопки награды и крестик закрытия AD — в пикселях экрана игры.
    reward_button_center: tuple[int, int] | None = None
    ad_close_center: tuple[int, int] | None = None
    # Путь к маппингу сырых состояний → канонические; по умолчанию
    # data/registry/state_mapping/<game_id>.yaml (см. planner/transfer.py).
    state_mapping_path: Path | None = None


class BcConfig(BaseModel):
    """Гиперпараметры imitation learning (V2.1, learning/bc.py)."""

    model_config = ConfigDict(extra="forbid")

    embedding_dim: int = Field(default=64, gt=0)
    hidden_dim: int = Field(default=128, gt=0)
    epochs: int = Field(default=30, gt=0)
    lr: float = Field(default=1e-3, gt=0)
    batch_size: int = Field(default=32, gt=0)
    val_split: float = Field(default=0.2, ge=0, lt=0.5)
    seed: int = 42
    top_k: tuple[int, ...] = (1, 3)
    onnx_opset: int = Field(default=17, ge=11)


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adb: AdbConfig = Field(default_factory=AdbConfig)
    capture: CaptureConfig = Field(default_factory=CaptureConfig)
    ocr: OcrConfig = Field(default_factory=OcrConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    control: ControlConfig = Field(default_factory=ControlConfig)
    emulator: EmulatorConfig = Field(default_factory=EmulatorConfig)
    reward: RewardConfig = Field(default_factory=RewardConfig)
    bc: BcConfig = Field(default_factory=BcConfig)
    transfer: TransferConfig = Field(default_factory=TransferConfig)
    transport: TransportConfig = Field(default_factory=TransportConfig)
    game: GameConfig | None = None


def _section_model(annotation: Any) -> type[BaseModel] | None:
    """Модель секции из аннотации поля AppConfig (с учётом Optional/Union)."""
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation
    for arg in get_args(annotation):
        if isinstance(arg, type) and issubclass(arg, BaseModel):
            return arg
    return None


def _expects_tuple(annotation: Any) -> bool:
    """Ожидает ли поле tuple-значение (в т.ч. через Optional[tuple[...]])."""
    if get_origin(annotation) is tuple:
        return True
    return any(_expects_tuple(arg) for arg in get_args(annotation) if arg is not type(None))


def _coerce_env_value(section_model: type[BaseModel], field_name: str, raw: str) -> Any:
    """Привести строку env к ожидаемому типу поля (пока — только tuple-разрез)."""
    field_info = section_model.model_fields[field_name]
    if _expects_tuple(field_info.annotation):
        return tuple(part.strip() for part in raw.split(",") if part.strip())
    return raw


def _apply_env(raw: dict[str, Any], environ: Mapping[str, str]) -> dict[str, Any]:
    """Наложить GAMEAGENT_<СЕКЦИЯ>_<ПОЛЕ> поверх YAML-словаря (in-place)."""
    for key, value in environ.items():
        if not key.startswith(ENV_PREFIX) or not value:
            continue
        section_name, _, field_name = key[len(ENV_PREFIX) :].lower().partition("_")
        if section_name not in AppConfig.model_fields:
            continue  # неизвестная секция (например, GAMEAGENT_LLM_API_KEY)
        section_model = _section_model(AppConfig.model_fields[section_name].annotation)
        if section_model is None or field_name not in section_model.model_fields:
            continue  # неизвестное поле — игнорируем, секреты не трогаем
        section_dict = raw.get(section_name)
        if section_dict is None:
            section_dict = {}
            raw[section_name] = section_dict
        if not isinstance(section_dict, dict):
            raise ConfigError(
                f"Секция '{section_name}' в YAML не является словарем, "
                f"поэтому env {key} нельзя применить"
            )
        section_dict[field_name] = _coerce_env_value(section_model, field_name, value)
    return raw


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Слить override поверх base: словари — рекурсивно, остальное — замена."""
    merged = dict(base)
    for key, value in override.items():
        existing = merged.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            merged[key] = _deep_merge(existing, value)
        else:
            merged[key] = value
    return merged


def _load_yaml_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(f"Файл конфигурации не найден: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Некорректный YAML в {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Ожидался YAML-словарь в {path}, получен {type(raw).__name__}")
    return raw


def load_config(
    path: Path | str = DEFAULT_CONFIG_PATH,
    *,
    base: Path | str | None = None,
    environ: Mapping[str, str] | None = None,
) -> AppConfig:
    """Загрузить и провалидировать конфигурацию.

    Args:
        path: YAML-файл (по умолчанию configs/default.yaml).
        base: базовый YAML, поверх которого накладывается path
            (например, default.yaml + configs/<game>.yaml с переопределениями).
        environ: env-переменные для переопределений; None — os.environ.

    Raises:
        ConfigError: файл отсутствует, YAML неверен, валидация не прошла.
    """
    merged_raw: dict[str, Any] = {}
    if base is not None:
        merged_raw = _load_yaml_dict(Path(base))
    merged_raw = _deep_merge(merged_raw, _load_yaml_dict(Path(path)))

    env = os.environ if environ is None else environ
    with_env = _apply_env(merged_raw, env)
    try:
        return AppConfig.model_validate(with_env)
    except ValidationError as exc:
        raise ConfigError(f"Конфигурация {path} невалидна:\n{exc}") from exc
