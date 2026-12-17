"""Юнит-тесты захвата: PNG-метаданные, capturer, CLI --dump на фейках."""

from __future__ import annotations

import io
import json
import struct
from collections.abc import Sequence
from pathlib import Path

import pytest

from gameagent.config import load_config
from gameagent.device import AdbError
from gameagent.models import Frame, OcrToken
from gameagent.perception.capture import (
    AdbScreenCapturer,
    CaptureError,
    main,
    parse_png_size,
    run_dump,
    save_frame,
)


def _png(width: int = 1080, height: int = 2400) -> bytes:
    """Минимальный валидный PNG (заголовок IHDR достаточен для parse_png_size)."""
    return (
        b"\x89PNG\r\n\x1a\n"
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", width, height)
        + b"\x00" * 16
    )


class FakeAdb:
    """AdbClient-фейк: отдаёт заранее подготовленные PNG-байты."""

    def __init__(self, png: bytes | None = None, error: Exception | None = None) -> None:
        self._png = png if png is not None else _png()
        self._error = error
        self.connected = False

    def is_connected(self) -> bool:
        return self._error is None

    def connect(self) -> None:
        if self._error is not None:
            raise self._error
        self.connected = True

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        return ""

    def screencap(self) -> bytes:
        if self._error is not None:
            raise self._error
        return self._png


class FakeOcr:
    def run(self, frame: Frame) -> list[OcrToken]:
        return [
            OcrToken(text="Play", confidence=0.95, bbox=(10, 10, 100, 60)),
            OcrToken(text="Gold 1,234", confidence=0.9, bbox=(10, 100, 200, 140)),
            OcrToken(text="Reward granted", confidence=0.99, bbox=(0, 0, 50, 30)),
        ]


def test_parse_png_size_reads_ihdr() -> None:
    assert parse_png_size(_png(800, 600)) == (800, 600)


def test_parse_png_size_rejects_non_png() -> None:
    with pytest.raises(CaptureError, match="не PNG"):
        parse_png_size(b"not a png at all........")


def test_parse_png_size_rejects_missing_ihdr() -> None:
    broken = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
    with pytest.raises(CaptureError, match="IHDR"):
        parse_png_size(broken)


def test_capturer_builds_frame() -> None:
    frame = AdbScreenCapturer(FakeAdb()).capture()
    assert frame.width == 1080
    assert frame.height == 2400
    assert frame.timestamp > 0
    assert frame.png_bytes.startswith(b"\x89PNG")


def test_capturer_wraps_bad_png_as_adb_error() -> None:
    with pytest.raises(AdbError, match="некорректный кадр"):
        AdbScreenCapturer(FakeAdb(png=b"garbage")).capture()


def test_save_frame_creates_dirs(tmp_path: Path) -> None:
    frame = AdbScreenCapturer(FakeAdb()).capture()
    path = save_frame(frame, tmp_path / "deep" / "frame.png")
    assert path.is_file()
    assert path.read_bytes() == frame.png_bytes


def test_run_dump_prints_parsed_fields(tmp_path: Path) -> None:
    cfg = load_config("configs/default.yaml", environ={})
    stdout = io.StringIO()
    code = run_dump(
        cfg,
        adb=FakeAdb(),
        ocr=FakeOcr(),
        out_dir=tmp_path,
        count=2,
        stdout=stdout,
    )
    assert code == 0
    results = json.loads(stdout.getvalue())
    assert len(results) == 2
    first = results[0]
    assert first["width"] == 1080
    assert Path(first["saved_to"]).is_file()
    assert {
        "text": first["numbers"][0]["text"],
        "value": first["numbers"][0]["value"],
    } == {"text": "Gold 1,234", "value": 1234.0}
    assert first["buttons"][0]["text"] == "Play"
    assert first["statuses"][0]["text"] == "Reward granted"
    assert len(first["tokens"]) == 3


def test_main_returns_2_when_adb_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "cfg.yaml"
    config.write_text(
        "adb:\n  executable: /nonexistent/adb-binary\n  connect_timeout_s: 1.0\n",
        encoding="utf-8",
    )
    code = main(["--dump", "--config", str(config), "--out", str(tmp_path / "frames")])
    assert code == 2
    captured = capsys.readouterr()
    assert "Ошибка захвата" in captured.err


def test_main_returns_2_on_bad_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    config = tmp_path / "bad.yaml"
    config.write_text("capture:\n  interval_s: -1\n", encoding="utf-8")
    code = main(["--dump", "--config", str(config)])
    assert code == 2
    assert "невалидна" in capsys.readouterr().err
