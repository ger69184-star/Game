"""Юнит-тесты конфиг-загрузчика: YAML, env-переопределения, валидация."""

from __future__ import annotations

from pathlib import Path

import pytest

from gameagent.config import (
    DEFAULT_CONFIG_PATH,
    AppConfig,
    ConfigError,
    load_config,
)

VALID_YAML = """
adb:
  serial: emulator-5554
capture:
  backend: minicap
  interval_s: 0.5
ocr:
  engine: tesseract
  languages: [en, ru]
logging:
  level: DEBUG
"""


def _write(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(content, encoding="utf-8")
    return path


def test_default_config_loads() -> None:
    cfg = load_config(DEFAULT_CONFIG_PATH, environ={})
    assert cfg.adb.executable == "adb"
    assert cfg.adb.serial is None
    assert cfg.capture.backend == "screencap"
    assert cfg.ocr.engine == "paddle"
    assert cfg.ocr.languages == ("en",)
    assert cfg.logging.json_logs is True
    assert cfg.game is None


def test_yaml_values_are_applied(tmp_path: Path) -> None:
    cfg = load_config(_write(tmp_path, VALID_YAML), environ={})
    assert cfg.adb.serial == "emulator-5554"
    assert cfg.capture.backend == "minicap"
    assert cfg.capture.interval_s == 0.5
    assert cfg.ocr.engine == "tesseract"
    assert cfg.ocr.languages == ("en", "ru")
    assert cfg.logging.level == "DEBUG"


def test_env_overrides_yaml(tmp_path: Path) -> None:
    cfg = load_config(
        _write(tmp_path, VALID_YAML),
        environ={
            "GAMEAGENT_ADB_SERIAL": "emulator-5556",
            "GAMEAGENT_CAPTURE_INTERVAL_S": "0.25",
            "GAMEAGENT_LOGGING_LEVEL": "ERROR",
        },
    )
    assert cfg.adb.serial == "emulator-5556"  # env побеждает YAML
    assert cfg.capture.interval_s == 0.25
    assert cfg.logging.level == "ERROR"
    assert cfg.ocr.engine == "tesseract"  # не тронутые поля остались


def test_env_creates_missing_section(tmp_path: Path) -> None:
    cfg = load_config(
        _write(tmp_path, "logging:\n  level: INFO\n"),
        environ={"GAMEAGENT_ADB_SERIAL": "emulator-5554"},
    )
    assert cfg.adb.serial == "emulator-5554"
    assert cfg.logging.level == "INFO"


def test_env_tuple_field_is_comma_split(tmp_path: Path) -> None:
    cfg = load_config(
        _write(tmp_path, VALID_YAML),
        environ={"GAMEAGENT_OCR_LANGUAGES": "ru, en"},
    )
    assert cfg.ocr.languages == ("ru", "en")


def test_env_can_set_game_section(tmp_path: Path) -> None:
    cfg = load_config(
        _write(tmp_path, ""),
        environ={"GAMEAGENT_GAME_ID": "my-game"},
    )
    assert cfg.game is not None
    assert cfg.game.id == "my-game"


def test_unknown_env_vars_are_ignored(tmp_path: Path) -> None:
    cfg = load_config(
        _write(tmp_path, VALID_YAML),
        environ={
            "GAMEAGENT_LLM_API_KEY": "sk-secret",  # секрет, не поле конфига
            "GAMEAGENT_NOT_A_SECTION_X": "1",
            "UNRELATED_VAR": "ok",
        },
    )
    assert cfg.llm.api_key_env == "GAMEAGENT_LLM_API_KEY"
    assert cfg.ocr.engine == "tesseract"


def test_empty_env_value_is_ignored(tmp_path: Path) -> None:
    cfg = load_config(
        _write(tmp_path, VALID_YAML),
        environ={"GAMEAGENT_ADB_SERIAL": ""},
    )
    assert cfg.adb.serial == "emulator-5554"  # значение из YAML


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="не найден"):
        load_config(tmp_path / "nope.yaml", environ={})


def test_invalid_value_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "capture:\n  interval_s: -1\n")
    with pytest.raises(ConfigError, match="невалидна"):
        load_config(path, environ={})


def test_unknown_key_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "capture:\n  fps: 30\n")
    with pytest.raises(ConfigError, match="невалидна"):
        load_config(path, environ={})


def test_bad_literal_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "capture:\n  backend: scrcpy\n")
    with pytest.raises(ConfigError, match="невалидна"):
        load_config(path, environ={})


def test_broken_yaml_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "adb: [unclosed\n")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(path, environ={})


def test_non_mapping_yaml_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, "- just\n- a\n- list\n")
    with pytest.raises(ConfigError, match="словарь"):
        load_config(path, environ={})


def test_game_duplicate_states_raise(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "game:\n  id: g1\n  states: [menu, menu, battle]\n",
    )
    with pytest.raises(ConfigError, match="невалидна"):
        load_config(path, environ={})


def test_full_game_config_valid(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "game:\n"
        "  id: g1\n"
        "  package: com.example.game\n"
        "  offer_goal: Дойти до completed\n"
        "  states: [menu, battle, shop, ad, level_complete]\n",
    )
    cfg = load_config(path, environ={})
    assert cfg.game is not None
    assert cfg.game.package == "com.example.game"
    assert len(cfg.game.states) == 5


def test_state_keywords_must_reference_known_states(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "game:\n"
        "  id: g1\n"
        "  states: [menu, battle]\n"
        "  state_keywords:\n"
        "    menu: [play]\n"
        "    inventory: [bag]\n",  # нет в states — ошибка
    )
    with pytest.raises(ConfigError, match="inventory"):
        load_config(path, environ={})


def test_state_keywords_valid(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "game:\n"
        "  id: g1\n"
        "  states: [menu, battle]\n"
        "  state_keywords:\n"
        "    menu: [play, home]\n"
        "    battle: [attack]\n",
    )
    cfg = load_config(path, environ={})
    assert cfg.game is not None
    assert cfg.game.state_keywords["battle"] == ("attack",)


def test_ocr_keywords_defaults_and_override(tmp_path: Path) -> None:
    base = load_config(DEFAULT_CONFIG_PATH, environ={})
    assert "reward granted" in base.ocr.status_keywords
    assert "play" in base.ocr.button_keywords

    path = _write(tmp_path, "ocr:\n  status_keywords: [level cleared]\n")
    cfg = load_config(path, environ={})
    assert cfg.ocr.status_keywords == ("level cleared",)


def test_adb_address_field(tmp_path: Path) -> None:
    base = load_config(DEFAULT_CONFIG_PATH, environ={})
    assert base.adb.address is None

    cfg = load_config(
        DEFAULT_CONFIG_PATH,
        environ={"GAMEAGENT_ADB_ADDRESS": "127.0.0.1:5555"},
    )
    assert cfg.adb.address == "127.0.0.1:5555"


def test_appconfig_is_the_public_type() -> None:
    cfg = load_config(DEFAULT_CONFIG_PATH, environ={})
    assert isinstance(cfg, AppConfig)


# ------------------------------------------------------------------- M2: секции


def test_control_and_emulator_sections(tmp_path: Path) -> None:
    base = load_config(DEFAULT_CONFIG_PATH, environ={})
    assert base.control.tap_jitter_px == 6.0
    assert base.emulator.restart_command is None

    path = _write(
        tmp_path,
        "control:\n  tap_jitter_px: 2.5\n  swipe_duration_ms: 150\n"
        "emulator:\n  restart_command: [/bin/emu, --restart]\n",
    )
    cfg = load_config(path, environ={})
    assert cfg.control.tap_jitter_px == 2.5
    assert cfg.control.swipe_duration_ms == 150
    assert cfg.emulator.restart_command == ("/bin/emu", "--restart")


def test_control_env_override(tmp_path: Path) -> None:
    cfg = load_config(
        DEFAULT_CONFIG_PATH,
        environ={"GAMEAGENT_CONTROL_TAP_JITTER_PX": "1.5"},
    )
    assert cfg.control.tap_jitter_px == 1.5


def test_base_and_game_merge(tmp_path: Path) -> None:
    game = _write(
        tmp_path,
        "capture:\n  interval_s: 0.25\n"
        "game:\n  id: merged\n  states: [menu]\n  policy:\n    menu: {kind: finish}\n",
    )
    cfg = load_config(game, base=DEFAULT_CONFIG_PATH, environ={})
    # из base
    assert cfg.adb.executable == "adb"
    assert cfg.ocr.engine == "paddle"
    # переопределение из game-файла
    assert cfg.capture.interval_s == 0.25
    # секция game
    assert cfg.game is not None and cfg.game.id == "merged"


def test_policy_requires_kind_specific_fields(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "game:\n  id: g\n  states: [menu]\n  policy:\n    menu: {kind: tap_point}\n",  # нет point
    )
    with pytest.raises(ConfigError, match="TAP_POINT требует point"):
        load_config(path, environ={})

    path2 = _write(
        tmp_path,
        "game:\n  id: g\n  states: [menu]\n  policy:\n    menu: {kind: swipe, point: [1, 2]}\n",
    )
    with pytest.raises(ConfigError, match="SWIPE требует"):
        load_config(path2, environ={})


def test_policy_state_must_exist(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "game:\n  id: g\n  states: [menu]\n  policy:\n    battle: {kind: finish}\n",
    )
    with pytest.raises(ConfigError, match="отсутствуют в game.states"):
        load_config(path, environ={})
