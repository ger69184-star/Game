"""Классификаторы состояний экрана (M1).

Два варианта:
- RuleStateClassifier — детерминированные правила по ключевым словам из
  configs/<game>.yaml (baseline, работает без обучения);
- SklearnStateClassifier — обучаемый на размеченных кадрах
  (OCR-токены через HashingVectorizer + гистограмма яркости кадра,
  LogisticRegression), сохраняется через joblib.

Разметка: JSON-файл {"имя_файла.png": "состояние", ...} рядом с кадрами.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

import cv2
import joblib
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.linear_model import LogisticRegression

from gameagent.models import Frame, OcrToken, ScreenState

if TYPE_CHECKING:
    from gameagent.config import GameConfig
    from gameagent.perception.interfaces import OcrEngine

_HIST_BINS = 32
_HASH_FEATURES = 64


class ClassificationError(RuntimeError):
    """Ошибка классификатора: нет правил, модель не обучена, плохая разметка."""


def _image_histogram(frame: Frame) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(frame.png_bytes, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return np.zeros(_HIST_BINS, dtype=np.float64)
    hist = cv2.calcHist([image], [0], None, [_HIST_BINS], [0, 256]).flatten()
    total = float(hist.sum())
    return hist / total if total > 0 else hist


def _token_texts(tokens: Sequence[OcrToken]) -> str:
    return " ".join(token.text for token in tokens)


class RuleStateClassifier:
    """StateClassifier по ключевым словам состояний (casefold-подстроки)."""

    def __init__(
        self,
        state_keywords: Mapping[str, Sequence[str]],
        *,
        default_state: str,
    ) -> None:
        if not state_keywords:
            raise ClassificationError("state_keywords пуст — нужен конфиг игры")
        if not default_state:
            raise ClassificationError("default_state обязателен")
        self._keywords = {
            state: tuple(word.casefold() for word in words)
            for state, words in state_keywords.items()
            if words
        }
        if not self._keywords:
            raise ClassificationError("ни у одного состояния нет ключевых слов")
        self._default_state = default_state

    @classmethod
    def from_game_config(cls, cfg: GameConfig) -> RuleStateClassifier:
        default = cfg.states[0] if cfg.states else next(iter(cfg.state_keywords), "unknown")
        return cls(cfg.state_keywords, default_state=default)

    def classify(self, frame: Frame, tokens: Sequence[OcrToken]) -> ScreenState:
        texts = [token.text.casefold() for token in tokens]
        scores = {
            state: sum(1 for word in words if any(word in text for text in texts))
            for state, words in self._keywords.items()
        }
        best_state = max(scores, key=lambda state: scores[state])
        hits = scores[best_state]
        if hits == 0:
            return ScreenState(
                name=self._default_state,
                confidence=0.0,
                tokens=tuple(tokens),
                frame_timestamp=frame.timestamp,
            )
        total = sum(scores.values())
        confidence = hits / total if total else 0.0
        return ScreenState(
            name=best_state,
            confidence=confidence,
            tokens=tuple(tokens),
            frame_timestamp=frame.timestamp,
        )


class SklearnStateClassifier:
    """Обучаемый классификатор: OCR-токены + гистограмма кадра → состояние."""

    def __init__(self) -> None:
        self._vectorizer = HashingVectorizer(
            n_features=_HASH_FEATURES,
            alternate_sign=False,
            lowercase=True,
        )
        self._model: Any = None  # LogisticRegression; тип Any — sklearn без py.typed

    @property
    def is_trained(self) -> bool:
        return self._model is not None

    def fit(self, samples: Sequence[tuple[Frame, Sequence[OcrToken], str]]) -> None:
        """Обучить на размеченных кадрах: (кадр, OCR-токены, состояние)."""
        if len(samples) < 2:
            raise ClassificationError("нужно минимум 2 размеченных примера")
        labels = [label for _, _, label in samples]
        if len(set(labels)) < 2:
            raise ClassificationError("нужно минимум 2 разных состояния")
        texts = [_token_texts(tokens) for _, tokens, _ in samples]
        hashed = self._vectorizer.transform(texts)
        histograms = np.vstack([_image_histogram(frame) for frame, _, _ in samples])
        features = np.hstack([hashed.toarray(), histograms])
        model = LogisticRegression(max_iter=1000)
        model.fit(features, labels)
        self._model = model

    def classify(self, frame: Frame, tokens: Sequence[OcrToken]) -> ScreenState:
        if self._model is None:
            raise ClassificationError("модель не обучена — вызови fit() или load()")
        features = self._features(frame, tokens)
        label = self._model.predict(features)[0]
        probabilities = self._model.predict_proba(features)[0]
        return ScreenState(
            name=str(label),
            confidence=float(max(probabilities)),
            tokens=tuple(tokens),
            frame_timestamp=frame.timestamp,
        )

    def _features(self, frame: Frame, tokens: Sequence[OcrToken]) -> np.ndarray:
        hashed = self._vectorizer.transform([_token_texts(tokens)]).toarray()
        return np.hstack([hashed, _image_histogram(frame)[np.newaxis, :]])

    def save(self, path: Path | str) -> Path:
        if self._model is None:
            raise ClassificationError("модель не обучена — нечего сохранять")
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": self._model, "hash_features": _HASH_FEATURES}, target)
        return target

    @classmethod
    def load(cls, path: Path | str) -> SklearnStateClassifier:
        source = Path(path)
        if not source.is_file():
            raise ClassificationError(f"файл модели не найден: {source}")
        payload = joblib.load(source)
        instance = cls()
        instance._model = payload["model"]
        return instance


def train_from_label_dir(
    frames_dir: Path | str,
    labels_path: Path | str,
    ocr: OcrEngine,
) -> SklearnStateClassifier:
    """Обучить классификатор по каталогу кадров + JSON-разметке.

    Args:
        frames_dir: каталог PNG-кадров.
        labels_path: JSON {"frame.png": "состояние", ...}.
        ocr: OcrEngine (что распознаёт кадры; в тестах — фейк).
    """
    frames_dir = Path(frames_dir)
    labels: dict[str, str] = json.loads(Path(labels_path).read_text(encoding="utf-8"))
    if not labels:
        raise ClassificationError("разметка пуста")
    samples: list[tuple[Frame, Sequence[OcrToken], str]] = []
    for index, (name, label) in enumerate(labels.items()):
        png = frames_dir / name
        if not png.is_file():
            raise ClassificationError(f"кадр из разметки не найден: {png}")
        data = png.read_bytes()
        frame = Frame(
            png_bytes=data,
            width=0,
            height=0,
            timestamp=float(index),
        )
        samples.append((frame, ocr.run(frame), label))
    classifier = SklearnStateClassifier()
    classifier.fit(samples)
    return classifier
