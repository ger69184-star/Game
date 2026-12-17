"""Модуль perception: захват, OCR, детекция, парсинг, классификатор состояний.

CLI захвата — отдельный модуль: ``python -m gameagent.perception.capture``
(намеренно не реэкспортируется отсюда, чтобы не ломать runpy).
"""

from gameagent.perception.classifier import (
    ClassificationError,
    RuleStateClassifier,
    SklearnStateClassifier,
    train_from_label_dir,
)
from gameagent.perception.detection import DetectionError, TemplateElementDetector
from gameagent.perception.interfaces import (
    ElementDetector,
    OcrEngine,
    ScreenCapturer,
    StateClassifier,
)
from gameagent.perception.ocr import (
    OcrError,
    PaddleOcrEngine,
    TesseractOcrEngine,
    create_ocr_engine,
)
from gameagent.perception.parse import NumberHit, ParsedScreen, extract_number, parse_screen

__all__ = [
    "ClassificationError",
    "DetectionError",
    "ElementDetector",
    "NumberHit",
    "OcrEngine",
    "OcrError",
    "PaddleOcrEngine",
    "ParsedScreen",
    "RuleStateClassifier",
    "ScreenCapturer",
    "SklearnStateClassifier",
    "StateClassifier",
    "TesseractOcrEngine",
    "TemplateElementDetector",
    "create_ocr_engine",
    "extract_number",
    "parse_screen",
    "train_from_label_dir",
]
