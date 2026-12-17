"""Юнит-тесты OCR-обёрток: фейковый paddle-движок, фолбэк, фабрика."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from gameagent.config import OcrConfig
from gameagent.models import Frame, OcrToken
from gameagent.perception.ocr import (
    OcrError,
    PaddleOcrEngine,
    TesseractOcrEngine,
    create_ocr_engine,
)


def _frame(width: int = 100, height: int = 50) -> Frame:
    image = np.full((height, width, 3), 128, dtype=np.uint8)
    ok, buf = cv2.imencode(".png", image)
    assert ok
    return Frame(png_bytes=buf.tobytes(), width=width, height=height, timestamp=1.0)


class FakePaddleBackend:
    """Имитирует paddleocr.PaddleOCR.predict: список dict-результатов."""

    def __init__(self, results: list[dict[str, object]] | None = None, fail: bool = False) -> None:
        self._results = results or []
        self._fail = fail

    def predict(self, _img: np.ndarray) -> list[dict[str, object]]:
        if self._fail:
            raise RuntimeError("models unavailable")
        return self._results


def _result(texts: list[str], scores: list[float], boxes: np.ndarray) -> dict[str, object]:
    return {"rec_texts": texts, "rec_scores": scores, "rec_boxes": boxes}


class FakeFallback:
    def __init__(self) -> None:
        self.calls = 0

    def run(self, frame: Frame) -> list[OcrToken]:
        self.calls += 1
        return [OcrToken(text="from-fallback", confidence=0.99, bbox=(0, 0, 1, 1))]


def test_paddle_engine_parses_and_filters_tokens() -> None:
    engine = PaddleOcrEngine(min_confidence=0.6)
    engine._engine = FakePaddleBackend(
        [
            _result(
                texts=["Play", "low", ""],
                scores=[0.95, 0.3, 0.99],
                boxes=np.array([[1, 2, 30, 40], [0, 0, 5, 5], [0, 0, 1, 1]]),
            )
        ]
    )
    tokens = engine.run(_frame())
    assert [t.text for t in tokens] == ["Play"]
    assert tokens[0].bbox == (1, 2, 30, 40)
    assert tokens[0].confidence == pytest.approx(0.95)


def test_paddle_engine_degrades_bbox_when_boxes_missing() -> None:
    engine = PaddleOcrEngine(min_confidence=0.5)
    engine._engine = FakePaddleBackend(
        [_result(texts=["Hi"], scores=[0.9], boxes=np.zeros((0, 4)))]
    )
    tokens = engine.run(_frame())
    assert tokens[0].bbox == (0, 0, 0, 0)


def test_paddle_engine_uses_fallback_on_failure() -> None:
    fallback = FakeFallback()
    engine = PaddleOcrEngine(fallback=fallback)
    engine._engine = FakePaddleBackend(fail=True)
    tokens = engine.run(_frame())
    assert fallback.calls == 1
    assert [t.text for t in tokens] == ["from-fallback"]


def test_paddle_engine_raises_without_fallback() -> None:
    engine = PaddleOcrEngine()
    engine._engine = FakePaddleBackend(fail=True)
    with pytest.raises(OcrError, match="predict"):
        engine.run(_frame())


def test_paddle_engine_rejects_non_png() -> None:
    engine = PaddleOcrEngine()
    bad = Frame(png_bytes=b"garbage", width=1, height=1, timestamp=0.0)
    with pytest.raises(OcrError, match="декодировать"):
        engine.run(bad)


def test_factory_paddle_has_tesseract_fallback() -> None:
    cfg = OcrConfig(engine="paddle")
    engine = create_ocr_engine(cfg)
    assert isinstance(engine, PaddleOcrEngine)
    assert isinstance(engine._fallback, TesseractOcrEngine)


def test_factory_tesseract() -> None:
    cfg = OcrConfig(engine="tesseract", languages=("ru",))
    engine = create_ocr_engine(cfg)
    assert isinstance(engine, TesseractOcrEngine)


def test_tesseract_engine_maps_languages() -> None:
    engine = TesseractOcrEngine(languages=("en", "ru"))
    assert engine._lang == "eng+rus"
