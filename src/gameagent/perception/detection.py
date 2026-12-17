"""Детекция UI-элементов по шаблонам OpenCV (M1).

Шаблоны — PNG-файлы в каталоге (configs/<game>/templates/), имя файла =
имя элемента. Позже (M4) сюда придёт YOLO.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import cv2
import numpy as np

from gameagent.models import Frame, UiElement


class DetectionError(RuntimeError):
    """Ошибка детекции: нет каталога шаблонов, битый шаблон и т.п."""


class TemplateElementDetector:
    """ElementDetector: cv2.matchTemplate (TM_CCOEFF_NORMED) по набору шаблонов."""

    def __init__(
        self,
        templates_dir: Path | str,
        *,
        threshold: float = 0.8,
        scales: Sequence[float] = (1.0,),
    ) -> None:
        self._dir = Path(templates_dir)
        self._threshold = threshold
        self._scales = tuple(scales) or (1.0,)
        if not self._dir.is_dir():
            raise DetectionError(f"каталог шаблонов не найден: {self._dir}")
        self._templates: dict[str, np.ndarray] = {}
        for path in sorted(self._dir.iterdir()):
            if path.suffix.lower() not in {".png", ".jpg", ".jpeg"}:
                continue
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                raise DetectionError(f"не удалось прочитать шаблон: {path}")
            self._templates[path.stem] = image

    def detect(self, frame: Frame) -> Sequence[UiElement]:
        image = cv2.imdecode(np.frombuffer(frame.png_bytes, np.uint8), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise DetectionError("некорректный PNG-кадр")
        found: list[UiElement] = []
        for name, template in self._templates.items():
            best = self._match(image, template)
            if best is not None:
                score, bbox = best
                found.append(UiElement(name=name, bbox=bbox, score=score))
        found.sort(key=lambda element: element.score, reverse=True)
        return found

    def _match(
        self, image: np.ndarray, template: np.ndarray
    ) -> tuple[float, tuple[int, int, int, int]] | None:
        best_score = -1.0
        best_bbox: tuple[int, int, int, int] | None = None
        for scale in self._scales:
            scaled = template
            if scale != 1.0:
                width = max(1, int(round(template.shape[1] * scale)))
                height = max(1, int(round(template.shape[0] * scale)))
                scaled = cv2.resize(template, (width, height))
            if scaled.shape[0] > image.shape[0] or scaled.shape[1] > image.shape[1]:
                continue
            result = cv2.matchTemplate(image, scaled, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            if max_val > best_score:
                best_score = float(max_val)
                x, y = max_loc
                best_bbox = (x, y, x + scaled.shape[1], y + scaled.shape[0])
        if best_bbox is None or best_score < self._threshold:
            return None
        return best_score, best_bbox
