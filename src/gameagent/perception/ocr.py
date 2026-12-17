"""OCR-обёртки M1: PaddleOCR (основной) + Tesseract (фолбэк).

Модели PaddleOCR скачиваются при первом обращении к сети издателя —
поэтому движок инициализируется лениво, а при сбое (нет сети/моделей)
данные берутся у фолбэк-движка.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from gameagent.models import Frame, OcrToken
from gameagent.perception.interfaces import OcrEngine

if TYPE_CHECKING:
    from gameagent.config import OcrConfig

# Языки конфига → коды Tesseract (остальное — как есть, Tesseract принимает
# свои коды вида "eng", "rus").
_TESSERACT_LANGS = {"en": "eng", "ru": "rus"}


class OcrError(RuntimeError):
    """Ошибка OCR: нет движка/моделей/бинарника, сбой инференса."""


def _decode_bgr(frame: Frame) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(frame.png_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise OcrError("не удалось декодировать PNG-кадр")
    return img


class PaddleOcrEngine:
    """PaddleOCR 3.x: predict() возвращает OCRResult с rec_texts/rec_scores/rec_boxes."""

    def __init__(
        self,
        *,
        languages: Sequence[str] = ("en",),
        min_confidence: float = 0.5,
        fallback: OcrEngine | None = None,
    ) -> None:
        self._languages = tuple(languages) or ("en",)
        self._min_confidence = min_confidence
        self._fallback = fallback
        self._engine: Any = None  # paddleocr.PaddleOCR, создаётся лениво

    def _ensure(self) -> Any:
        if self._engine is None:
            try:
                from paddleocr import PaddleOCR
            except ImportError as exc:
                raise OcrError("paddleocr не установлен") from exc
            try:
                self._engine = PaddleOCR(lang=self._languages[0])
            except Exception as exc:  # paddle кидает разные ошибки при загрузке моделей
                raise OcrError(f"инициализация PaddleOCR: {exc}") from exc
        return self._engine

    def run(self, frame: Frame) -> Sequence[OcrToken]:
        try:
            return self._run_paddle(frame)
        except OcrError:
            if self._fallback is None:
                raise
            return self._fallback.run(frame)

    def _run_paddle(self, frame: Frame) -> Sequence[OcrToken]:
        img = _decode_bgr(frame)
        try:
            results = self._ensure().predict(img)
        except OcrError:
            raise
        except Exception as exc:
            raise OcrError(f"PaddleOCR predict: {exc}") from exc

        tokens: list[OcrToken] = []
        for res in results:
            texts: list[str] = list(res["rec_texts"])
            scores: list[float] = [float(s) for s in res["rec_scores"]]
            boxes = res["rec_boxes"]
            # strict=False: при рассинхроне массивов в результате просто
            # отбрасываем «хвост», а не роняем весь кадр.
            for index, (text, score) in enumerate(zip(texts, scores, strict=False)):
                if score < self._min_confidence or not text.strip():
                    continue
                tokens.append(
                    OcrToken(
                        text=text.strip(),
                        confidence=score,
                        bbox=_box_at(boxes, index),
                    )
                )
        return tokens


def _box_at(boxes: Any, index: int) -> tuple[int, int, int, int]:
    """rec_boxes — np.ndarray (N, 4) [x1, y1, x2, y2]; пустой результат — shape (0,)."""
    try:
        row = boxes[index]
        return (int(row[0]), int(row[1]), int(row[2]), int(row[3]))
    except (IndexError, TypeError, ValueError):
        return (0, 0, 0, 0)


class TesseractOcrEngine:
    """Фолбэк на Tesseract через pytesseract (нужен бинарник tesseract в PATH)."""

    def __init__(self, *, languages: Sequence[str] = ("en",), min_confidence: float = 0.5) -> None:
        self._lang = "+".join(_TESSERACT_LANGS.get(lang, lang) for lang in languages) or "eng"
        self._min_confidence = min_confidence

    def run(self, frame: Frame) -> Sequence[OcrToken]:
        try:
            import pytesseract
            from PIL import Image
        except ImportError as exc:
            raise OcrError("pytesseract/Pillow не установлены") from exc

        try:
            image = Image.open(io.BytesIO(frame.png_bytes))
            data = pytesseract.image_to_data(
                image,
                lang=self._lang,
                output_type=pytesseract.Output.DICT,
            )
        except Exception as exc:
            raise OcrError(f"Tesseract: {exc} (бинарник tesseract установлен?)") from exc

        tokens: list[OcrToken] = []
        for i, text in enumerate(data.get("text", [])):
            if not str(text).strip():
                continue
            try:
                confidence = float(data["conf"][i]) / 100.0
            except (KeyError, TypeError, ValueError):
                confidence = 0.0
            if confidence < self._min_confidence:
                continue
            left = int(data["left"][i])
            top = int(data["top"][i])
            tokens.append(
                OcrToken(
                    text=str(text).strip(),
                    confidence=confidence,
                    bbox=(left, top, left + int(data["width"][i]), top + int(data["height"][i])),
                )
            )
        return tokens


def create_ocr_engine(cfg: OcrConfig) -> OcrEngine:
    """Собрать движок из конфига: paddle — с автоматическим фолбэком на tesseract."""
    if cfg.engine == "tesseract":
        return TesseractOcrEngine(languages=cfg.languages, min_confidence=cfg.min_confidence)
    return PaddleOcrEngine(
        languages=cfg.languages,
        min_confidence=cfg.min_confidence,
        fallback=TesseractOcrEngine(languages=cfg.languages, min_confidence=cfg.min_confidence),
    )
