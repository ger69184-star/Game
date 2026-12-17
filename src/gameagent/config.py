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

    @model_validator(mode="after")
    def _check_states(self) -> GameConfig:
        if any(not state.strip() for state in self.states):
            raise ValueError("game.states не должен содержать пустых строк")
        if len(set(self.states)) != len(self.states):
            raise ValueError("game.states не должен содержать дубликатов")
        unknown = [key for key in self.state_keywords if key not in self.states]
        if unknown:
            raise ValueError(f"game.state_keywords: состояния {unknown} отсутствуют в game.states")
        return self


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    adb: AdbConfig = Field(default_factory=AdbConfig)
    capture: CaptureConfig = Field(default_factory=CaptureConfig)
    ocr: OcrConfig = Field(default_factory=OcrConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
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


def load_config(
    path: Path | str = DEFAULT_CONFIG_PATH,
    *,
    environ: Mapping[str, str] | None = None,
) -> AppConfig:
    """Загрузить и провалидировать конфигурацию.

    Args:
        path: YAML-файл (по умолчанию configs/default.yaml).
        environ: env-переменные для переопределений; None — os.environ.

    Raises:
        ConfigError: файл отсутствует, YAML неверен, валидация не прошла.
    """
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"Файл конфигурации не найден: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"Некорректный YAML в {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Ожидался YAML-словарь в {path}, получен {type(raw).__name__}")

    env = os.environ if environ is None else environ
    merged = _apply_env(dict(raw), env)
    try:
        return AppConfig.model_validate(merged)
    except ValidationError as exc:
        raise ConfigError(f"Конфигурация {path} невалидна:\n{exc}") from exc
