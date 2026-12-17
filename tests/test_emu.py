"""Интеграционные тесты на реальном эмуляторе (BlueStacks + включённый ADB).

Маркер ``emu``: в CI не выполняются (`pytest -m "not emu"`), запускаются
локально на машине с эмулятором. Реализация полная, не скелет.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gameagent.config import DEFAULT_CONFIG_PATH, load_config
from gameagent.device import SubprocessAdbClient
from gameagent.perception.capture import AdbScreenCapturer, save_frame
from gameagent.perception.ocr import create_ocr_engine
from gameagent.perception.parse import parse_screen

pytestmark = pytest.mark.emu


def _connected_client() -> SubprocessAdbClient:
    cfg = load_config(DEFAULT_CONFIG_PATH)
    client = SubprocessAdbClient.from_config(cfg.adb)
    client.connect()
    return client


def test_emulator_is_reachable() -> None:
    client = _connected_client()
    assert client.is_connected(), (
        "эмулятор недоступен: включи Android Debug Bridge в BlueStacks "
        "и проверь adb.address в конфиге"
    )


def test_capture_frame_from_emulator(tmp_path: Path) -> None:
    client = _connected_client()
    frame = AdbScreenCapturer(client).capture()
    assert frame.png_bytes.startswith(b"\x89PNG")
    assert frame.width > 0 and frame.height > 0
    saved = save_frame(frame, tmp_path / "emu_frame.png")
    assert saved.stat().st_size == len(frame.png_bytes)


def test_real_ocr_on_emulator_frame(tmp_path: Path) -> None:
    """Требует скачанных моделей PaddleOCR (первый запуск качает их сам)."""
    cfg = load_config(DEFAULT_CONFIG_PATH)
    client = _connected_client()
    frame = AdbScreenCapturer(client).capture()
    save_frame(frame, tmp_path / "emu_frame.png")

    engine = create_ocr_engine(cfg.ocr)
    tokens = engine.run(frame)
    assert tokens, "OCR не вернул ни одного токена — проверь модель/язык"
    for token in tokens:
        assert token.confidence >= cfg.ocr.min_confidence
        assert token.text.strip()

    parsed = parse_screen(
        tokens,
        button_keywords=cfg.ocr.button_keywords,
        status_keywords=cfg.ocr.status_keywords,
    )
    assert len(parsed.tokens) == len(tokens)


def test_input_driver_tap_smoke() -> None:
    """Смоук ввода: тап в угол экрана (2, 2) — не должен ронять ADB."""
    from gameagent.control.input import AdbInputDriver, HumanizedInputDriver
    from gameagent.control.jitter import NullJitter

    client = _connected_client()
    driver = HumanizedInputDriver(
        AdbInputDriver(client),
        NullJitter(),
        sleep=lambda _s: None,
    )
    driver.tap(2, 2)
    assert client.is_connected()
