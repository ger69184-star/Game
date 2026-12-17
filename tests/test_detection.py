"""Юнит-тесты детектора шаблонов: синтетические кадры, без эмулятора."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from gameagent.models import Frame
from gameagent.perception.detection import DetectionError, TemplateElementDetector


def _frame_from(image: np.ndarray) -> Frame:
    ok, buf = cv2.imencode(".png", image)
    assert ok
    return Frame(
        png_bytes=buf.tobytes(), width=image.shape[1], height=image.shape[0], timestamp=1.0
    )


def _scene() -> np.ndarray:
    """Сцена 200x200: чёрный фон + яркий паттерн-квадрат в (50, 50) 40x40."""
    image = np.zeros((200, 200), dtype=np.uint8)
    image[50:90, 50:90] = 255
    image[55:60, 55:85] = 0
    image[70:75, 55:85] = 0
    return image


def test_detect_finds_template(tmp_path: Path) -> None:
    scene = _scene()
    template = scene[50:90, 50:90]
    cv2.imwrite(str(tmp_path / "play.png"), template)

    detector = TemplateElementDetector(tmp_path, threshold=0.9)
    found = detector.detect(_frame_from(scene))

    assert len(found) == 1
    element = found[0]
    assert element.name == "play"
    assert element.score >= 0.9
    assert abs(element.bbox[0] - 50) <= 1
    assert abs(element.bbox[1] - 50) <= 1
    assert element.center == (
        (element.bbox[0] + element.bbox[2]) // 2,
        (element.bbox[1] + element.bbox[3]) // 2,
    )


def test_detect_returns_empty_when_not_found(tmp_path: Path) -> None:
    template = _scene()[50:90, 50:90]
    cv2.imwrite(str(tmp_path / "play.png"), template)

    rng = np.random.default_rng(0)
    noise = rng.integers(0, 255, size=(200, 200), dtype=np.uint8)
    detector = TemplateElementDetector(tmp_path, threshold=0.99)
    assert detector.detect(_frame_from(noise)) == []


def test_detect_multiple_templates_sorted_by_score(tmp_path: Path) -> None:
    scene = _scene()
    cv2.imwrite(str(tmp_path / "a.png"), scene[50:90, 50:90])
    cv2.imwrite(str(tmp_path / "b.png"), scene[50:70, 50:70])
    detector = TemplateElementDetector(tmp_path, threshold=0.9)
    found = detector.detect(_frame_from(scene))
    assert len(found) == 2
    assert found[0].score >= found[1].score


def test_missing_templates_dir_raises(tmp_path: Path) -> None:
    with pytest.raises(DetectionError, match="не найден"):
        TemplateElementDetector(tmp_path / "nope")


def test_empty_templates_dir_detects_nothing(tmp_path: Path) -> None:
    detector = TemplateElementDetector(tmp_path)
    assert detector.detect(_frame_from(_scene())) == []


def test_broken_template_file_raises(tmp_path: Path) -> None:
    (tmp_path / "broken.png").write_bytes(b"not an image")
    with pytest.raises(DetectionError, match="прочитать шаблон"):
        TemplateElementDetector(tmp_path)
