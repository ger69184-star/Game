"""Юнит-тесты классификаторов состояний: правила + обучение на синтетике."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from gameagent.models import Frame, OcrToken
from gameagent.perception.classifier import (
    ClassificationError,
    RuleStateClassifier,
    SklearnStateClassifier,
    train_from_label_dir,
)

STATES = ("menu", "battle", "shop", "ad", "level_complete")
STATE_WORDS = {
    "menu": ("play", "home", "lobby"),
    "battle": ("attack", "enemy", "fight"),
    "shop": ("buy", "store", "price"),
    "ad": ("watch", "video", "double"),
    "level_complete": ("victory", "cleared", "complete"),
}


def _frame(value: int, seed: int) -> Frame:
    rng = np.random.default_rng(seed)
    image = np.full((64, 64), value, dtype=np.int16)
    image = np.clip(image + rng.integers(-5, 6, size=(64, 64)), 0, 255).astype(np.uint8)
    ok, buf = cv2.imencode(".png", image)
    assert ok
    return Frame(png_bytes=buf.tobytes(), width=64, height=64, timestamp=float(seed))


def _tokens(state: str, seed: int) -> list[OcrToken]:
    words = STATE_WORDS[state]
    rng = np.random.default_rng(seed)
    picked = [words[int(i)] for i in rng.integers(0, len(words), size=4)]
    return [OcrToken(text=word, confidence=0.9, bbox=(0, 0, 5, 5)) for word in picked]


# --------------------------------------------------------------------------- rules


def test_rule_classifier_picks_state_by_keywords() -> None:
    clf = RuleStateClassifier(
        {"menu": ["play"], "battle": ["attack"]},
        default_state="menu",
    )
    frame = _frame(128, seed=1)
    menu = clf.classify(frame, [OcrToken("Play", 0.9, (0, 0, 1, 1))])
    assert menu.name == "menu"
    assert menu.confidence > 0

    battle = clf.classify(
        frame,
        [OcrToken("Attack!", 0.9, (0, 0, 1, 1)), OcrToken("Enemy", 0.9, (0, 0, 1, 1))],
    )
    assert battle.name == "battle"


def test_rule_classifier_falls_back_to_default() -> None:
    clf = RuleStateClassifier({"menu": ["play"]}, default_state="menu")
    state = clf.classify(_frame(0, seed=2), [OcrToken("nothing relevant", 0.9, (0, 0, 1, 1))])
    assert state.name == "menu"
    assert state.confidence == 0.0


def test_rule_classifier_rejects_empty_rules() -> None:
    with pytest.raises(ClassificationError):
        RuleStateClassifier({}, default_state="menu")
    with pytest.raises(ClassificationError):
        RuleStateClassifier({"menu": []}, default_state="menu")
    with pytest.raises(ClassificationError):
        RuleStateClassifier({"menu": ["play"]}, default_state="")


def test_rule_classifier_from_game_config(tmp_path: Path) -> None:
    from gameagent.config import GameConfig

    cfg = GameConfig(id="g1", states=STATES, state_keywords={"menu": ("play",)})
    clf = RuleStateClassifier.from_game_config(cfg)
    state = clf.classify(_frame(1, seed=3), [OcrToken("Play now", 0.9, (0, 0, 1, 1))])
    assert state.name == "menu"


# ------------------------------------------------------------------ trainable


def _training_samples() -> list[tuple[Frame, list[OcrToken], str]]:
    samples: list[tuple[Frame, list[OcrToken], str]] = []
    for index, state in enumerate(STATES):
        value = 20 + index * 50  # у каждого состояния свой тон кадра
        for rep in range(8):
            seed = index * 100 + rep
            samples.append((_frame(value, seed), _tokens(state, seed), state))
    return samples


def test_sklearn_classifier_learns_five_states() -> None:
    clf = SklearnStateClassifier()
    clf.fit(_training_samples())
    assert clf.is_trained

    correct = 0
    total = 0
    for index, state in enumerate(STATES):
        for rep in range(3):
            seed = 1000 + index * 10 + rep
            predicted = clf.classify(_frame(20 + index * 50, seed), _tokens(state, seed))
            correct += predicted.name == state
            total += 1
            assert predicted.confidence > 0.5
    assert correct / total >= 0.8


def test_sklearn_classifier_save_load_roundtrip(tmp_path: Path) -> None:
    clf = SklearnStateClassifier()
    clf.fit(_training_samples())
    path = clf.save(tmp_path / "models" / "states.joblib")
    assert path.is_file()

    loaded = SklearnStateClassifier.load(path)
    frame = _frame(20, seed=42)
    tokens = _tokens("menu", seed=42)
    assert loaded.classify(frame, tokens).name == clf.classify(frame, tokens).name


def test_sklearn_classifier_errors(tmp_path: Path) -> None:
    fresh = SklearnStateClassifier()
    with pytest.raises(ClassificationError, match="не обучена"):
        fresh.classify(_frame(0, seed=1), [])
    with pytest.raises(ClassificationError, match="нечего сохранять"):
        fresh.save(tmp_path / "x.joblib")

    with pytest.raises(ClassificationError, match="минимум 2 размеченных"):
        SklearnStateClassifier().fit([(_frame(0, 1), [], "menu")])
    with pytest.raises(ClassificationError, match="минимум 2 разных"):
        SklearnStateClassifier().fit([(_frame(0, 1), [], "menu"), (_frame(1, 2), [], "menu")])
    with pytest.raises(ClassificationError, match="не найден"):
        SklearnStateClassifier.load(tmp_path / "missing.joblib")


def test_train_from_label_dir(tmp_path: Path) -> None:
    frames_dir = tmp_path / "frames"
    frames_dir.mkdir()
    labels: dict[str, str] = {}
    for index, state in enumerate(STATES):
        for rep in range(2):
            name = f"{state}_{rep}.png"
            # яркость кодирует состояние — и для картинки, и для фейкового OCR
            image = np.full((32, 32), 20 + index * 50, dtype=np.uint8)
            cv2.imwrite(str(frames_dir / name), image)
            labels[name] = state
    labels_path = tmp_path / "labels.json"
    labels_path.write_text(json.dumps(labels), encoding="utf-8")

    class MeanOcr:
        """Фейковый OCR: возвращает среднюю яркость кадра как «токен»."""

        def run(self, frame: Frame) -> list[OcrToken]:
            image = cv2.imdecode(np.frombuffer(frame.png_bytes, np.uint8), cv2.IMREAD_GRAYSCALE)
            assert image is not None
            mean = int(round(float(image.mean())))
            return [OcrToken(text=str(mean), confidence=1.0, bbox=(0, 0, 1, 1))]

    clf = train_from_label_dir(frames_dir, labels_path, MeanOcr())
    assert clf.is_trained

    probe = Frame(
        png_bytes=cv2.imencode(".png", np.full((32, 32), 20, dtype=np.uint8))[1].tobytes(),
        width=32,
        height=32,
        timestamp=0.0,
    )
    assert clf.classify(probe, MeanOcr().run(probe)).name == "menu"


def test_train_from_label_dir_rejects_empty_and_missing(tmp_path: Path) -> None:
    class UnusedOcr:
        def run(self, frame: Frame) -> list[OcrToken]:
            raise AssertionError("OCR не должен вызываться")

    frames_dir = tmp_path / "frames"
    frames_dir.mkdir()
    empty = tmp_path / "empty.json"
    empty.write_text("{}", encoding="utf-8")
    with pytest.raises(ClassificationError, match="пуста"):
        train_from_label_dir(frames_dir, empty, ocr=UnusedOcr())

    missing = tmp_path / "missing.json"
    missing.write_text(json.dumps({"nope.png": "menu"}), encoding="utf-8")
    with pytest.raises(ClassificationError, match="не найден"):
        train_from_label_dir(frames_dir, missing, ocr=UnusedOcr())
