"""Юнит-тесты логгера: JSON-строки в файле, обязательные поля."""

from __future__ import annotations

import json
from pathlib import Path

from gameagent.config import LoggingConfig
from gameagent.logging_setup import get_logger, setup_logging


def test_json_log_file_contains_structured_records(tmp_path: Path) -> None:
    cfg = LoggingConfig(level="INFO", directory=tmp_path / "logs", json_logs=True)
    log_file = setup_logging(cfg)

    assert log_file == tmp_path / "logs" / "gameagent.log"
    assert log_file.is_file()

    logger = get_logger("test.logger")
    logger.info("step_finished", state="menu", action="tap", outcome="ok")

    lines = [line for line in log_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines, "лог-файл пуст"
    record = json.loads(lines[-1])

    # Поля, которые требуются на каждом шаге агента (timestamp, state, ...)
    assert record["event"] == "step_finished"
    assert record["level"] == "info"
    assert "timestamp" in record
    assert record["state"] == "menu"
    assert record["action"] == "tap"
    assert record["outcome"] == "ok"


def test_setup_logging_is_idempotent(tmp_path: Path) -> None:
    cfg = LoggingConfig(level="DEBUG", directory=tmp_path / "logs", json_logs=True)
    first = setup_logging(cfg)
    second = setup_logging(cfg)
    assert first == second

    get_logger("test.logger").debug("ping")
    lines = [line for line in first.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert json.loads(lines[-1])["event"] == "ping"


def test_non_json_mode_writes_plain_text(tmp_path: Path) -> None:
    cfg = LoggingConfig(level="INFO", directory=tmp_path / "logs", json_logs=False)
    log_file = setup_logging(cfg)
    get_logger("test.logger").info("plain message")
    content = log_file.read_text(encoding="utf-8")
    assert "plain message" in content
    assert '"event"' not in content
