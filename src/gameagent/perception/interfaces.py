"""perception — захват экрана, OCR, детекция UI-элементов, классификатор состояний.

Реализации приходят в M1: capture через ADB, OCR PaddleOCR (+Tesseract
фолбэк), детектор на шаблонах OpenCV, обучаемый классификатор состояний.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from gameagent.models import Frame, OcrToken, ScreenState, UiElement

__all__ = [
    "ElementDetector",
    "OcrEngine",
    "ScreenCapturer",
    "StateClassifier",
]


@runtime_checkable
class ScreenCapturer(Protocol):
    """Захват кадра экрана (M1: adb screencap / minicap)."""

    def capture(self) -> Frame: ...


@runtime_checkable
class OcrEngine(Protocol):
    """OCR-движок поверх кадра; отдаёт токены с bbox и уверенностью."""

    def run(self, frame: Frame) -> Sequence[OcrToken]: ...


@runtime_checkable
class ElementDetector(Protocol):
    """Детекция UI-элементов: шаблоны OpenCV (M1), YOLO — M4."""

    def detect(self, frame: Frame) -> Sequence[UiElement]: ...


@runtime_checkable
class StateClassifier(Protocol):
    """Классифицирует кадр в состояние из configs/<game>.yaml (>= 5 состояний)."""

    def classify(self, frame: Frame, tokens: Sequence[OcrToken]) -> ScreenState: ...
