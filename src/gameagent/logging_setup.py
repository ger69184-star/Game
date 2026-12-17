"""Настройка структурного логирования (structlog, JSON в logs/).

`setup_logging` вызывается один раз на процесс (CLI/агент); `get_logger`
доступен везде и работает даже до настройки (дефолтный renderer structlog).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, cast

import structlog

from gameagent.config import LoggingConfig

_LOG_FILE_NAME = "gameagent.log"


def _pre_chain() -> list[Any]:
    # Общая цепочка: и для structlog-записей, и для «чужих» logging-записей.
    return [
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]


def setup_logging(config: LoggingConfig | None = None) -> Path:
    """Сконфигурировать structlog + файловый/console handler.

    Returns:
        Путь к файлу лога (logs/gameagent.log или из config.directory).
    """
    cfg = config or LoggingConfig()
    log_dir = Path(cfg.directory)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / _LOG_FILE_NAME

    chain = _pre_chain()
    renderer: Any = (
        structlog.processors.JSONRenderer() if cfg.json_logs else structlog.dev.ConsoleRenderer()
    )
    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=chain,
    )

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(cfg.level)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    stream_handler = logging.StreamHandler(sys.stderr)
    stream_handler.setFormatter(formatter)
    root.addHandler(stream_handler)

    structlog.configure(
        processors=[*chain, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
    return log_file


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Возвращает привязанный logger; до setup_logging работает с дефолтами."""
    return cast(structlog.stdlib.BoundLogger, structlog.get_logger(name))
