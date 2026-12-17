"""Захват экрана через ADB + CLI разведки кадров.

CLI: ``python -m gameagent.perception.capture --dump`` — снимает кадр(ы),
сохраняет PNG в capture.output_dir и печатает распознанные поля (JSON).
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
import time
from pathlib import Path
from typing import TextIO

from gameagent.config import DEFAULT_CONFIG_PATH, AppConfig, ConfigError, load_config
from gameagent.device import AdbClient, AdbError, SubprocessAdbClient
from gameagent.logging_setup import get_logger, setup_logging
from gameagent.models import Frame
from gameagent.perception.interfaces import OcrEngine
from gameagent.perception.ocr import OcrError, create_ocr_engine
from gameagent.perception.parse import parse_screen

_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class CaptureError(RuntimeError):
    """Ошибка захвата (битые PNG-байты и т.п.)."""


def parse_png_size(data: bytes) -> tuple[int, int]:
    """Размеры из IHDR PNG: (width, height)."""
    if len(data) < 24 or not data.startswith(_PNG_MAGIC):
        raise CaptureError("это не PNG")
    if data[12:16] != b"IHDR":
        raise CaptureError("в PNG нет IHDR-блока")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


class AdbScreenCapturer:
    """ScreenCapturer поверх AdbClient (реализация M1)."""

    def __init__(self, adb: AdbClient) -> None:
        self._adb = adb

    def capture(self) -> Frame:
        png = self._adb.screencap()
        try:
            width, height = parse_png_size(png)
        except CaptureError as exc:
            raise AdbError(f"некорректный кадр с устройства: {exc}") from exc
        return Frame(png_bytes=png, width=width, height=height, timestamp=time.time())


def save_frame(frame: Frame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(frame.png_bytes)
    return path


def dump_once(
    cfg: AppConfig,
    *,
    adb: AdbClient | None = None,
    ocr: OcrEngine | None = None,
    out_dir: Path | None = None,
    index: int = 0,
) -> dict[str, object]:
    """Один цикл: кадр → PNG на диск → OCR → распознанные поля (dict для JSON)."""
    client = adb if adb is not None else SubprocessAdbClient.from_config(cfg.adb)
    engine = ocr if ocr is not None else create_ocr_engine(cfg.ocr)
    frame = AdbScreenCapturer(client).capture()
    target = Path(out_dir if out_dir is not None else cfg.capture.output_dir)
    saved = save_frame(frame, target / f"frame_{int(frame.timestamp)}_{index}.png")
    tokens = engine.run(frame)
    parsed = parse_screen(
        tokens,
        button_keywords=cfg.ocr.button_keywords,
        status_keywords=cfg.ocr.status_keywords,
    )
    return {
        "saved_to": str(saved),
        "width": frame.width,
        "height": frame.height,
        "timestamp": frame.timestamp,
        "numbers": [
            {"text": hit.text, "value": hit.value, "bbox": list(hit.bbox)} for hit in parsed.numbers
        ],
        "buttons": [{"text": t.text, "confidence": t.confidence} for t in parsed.buttons],
        "statuses": [{"text": t.text, "confidence": t.confidence} for t in parsed.statuses],
        "tokens": [{"text": t.text, "confidence": t.confidence} for t in parsed.tokens],
    }


def run_dump(
    cfg: AppConfig,
    *,
    adb: AdbClient | None = None,
    ocr: OcrEngine | None = None,
    out_dir: Path | None = None,
    count: int = 1,
    stdout: TextIO = sys.stdout,
) -> int:
    client = adb if adb is not None else SubprocessAdbClient.from_config(cfg.adb)
    client.connect()
    engine = ocr if ocr is not None else create_ocr_engine(cfg.ocr)
    results = [
        dump_once(cfg, adb=client, ocr=engine, out_dir=out_dir, index=i) for i in range(count)
    ]
    json.dump(results, stdout, ensure_ascii=False, indent=2)
    stdout.write("\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m gameagent.perception.capture",
        description="Захват кадра экрана через ADB и печать распознанных полей.",
    )
    parser.add_argument(
        "--dump",
        action="store_true",
        required=True,
        help="снять кадр(ы), сохранить PNG и напечатать распознанные поля (JSON)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"YAML-конфиг (по умолчанию {DEFAULT_CONFIG_PATH})",
    )
    parser.add_argument("--out", type=Path, default=None, help="каталог для PNG-дампов")
    parser.add_argument("--count", type=int, default=1, help="сколько кадров снять")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count должен быть >= 1")
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    setup_logging(cfg.logging)
    logger = get_logger("perception.capture")
    try:
        code = run_dump(cfg, out_dir=args.out, count=args.count)
    except (AdbError, OcrError) as exc:
        logger.error("dump_failed", error=str(exc))
        print(f"Ошибка захвата: {exc}", file=sys.stderr)
        return 2
    logger.info("dump_done", count=args.count)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
