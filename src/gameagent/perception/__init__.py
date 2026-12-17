"""Интерфейсы модуля perception (см. docstring в perception/__init__)."""

from gameagent.perception.interfaces import (
    ElementDetector,
    OcrEngine,
    ScreenCapturer,
    StateClassifier,
)

__all__ = [
    "ElementDetector",
    "OcrEngine",
    "ScreenCapturer",
    "StateClassifier",
]
