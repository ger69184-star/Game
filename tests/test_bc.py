"""Imitation learning: фичи, обучение, top-1/top-3, ONNX-паритет (V2.1)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from gameagent.config import BcConfig
from gameagent.learning.bc import (
    BehaviorCloner,
    OnnxPredictor,
    action_vocab,
    load_vocab,
    save_vocab,
    screen_features,
    text_features,
)
from gameagent.models import Action, ActionKind

CONFIG = BcConfig(epochs=40, batch_size=8, lr=0.01, seed=7, val_split=0.25)


def _vocab() -> dict[str, Action]:
    return action_vocab(
        [
            Action(kind=ActionKind.TAP_ELEMENT, target="start"),
            Action(kind=ActionKind.TAP_POINT, point=(100, 200)),
            Action(kind=ActionKind.TYPE_TEXT, text="restart"),
            Action(kind=ActionKind.FINISH),
            Action(kind=ActionKind.WAIT),
        ]
    )


# Действие детерминированно зависит от состояния — линейно разделимо.
_ACTION_BY_STATE = {
    "MENU": Action(kind=ActionKind.TAP_ELEMENT, target="start"),
    "COMBAT": Action(kind=ActionKind.TAP_POINT, point=(100, 200)),
    "SHOP": Action(kind=ActionKind.TYPE_TEXT, text="restart"),
    "REWARD": Action(kind=ActionKind.FINISH),
    "LOADING": Action(kind=ActionKind.WAIT),
}


def _synthetic_samples(n: int = 64) -> list[tuple[np.ndarray, Action]]:
    """Синтетика: действие — функция состояния (lin.-разделимо)."""
    rng = np.random.default_rng(0)
    samples: list[tuple[np.ndarray, Action]] = []
    for i in range(n):
        state = list(_ACTION_BY_STATE)[i % len(_ACTION_BY_STATE)]
        text = f"level {i % 7} coins {i % 13}" if i % 2 else "claim reward now"
        features = screen_features(state, text, 1080, 1920)
        noise = rng.normal(0, 0.01, size=features.shape).astype(np.float32)
        samples.append((features + noise, _ACTION_BY_STATE[state]))
    return samples


def test_text_features_are_deterministic_and_sized() -> None:
    a = text_features("Claim Reward now")
    b = text_features("claim reward now")
    assert a.shape == (64,)
    assert np.array_equal(a, b)
    assert a.sum() == 3  # три слова


def test_screen_features_shape() -> None:
    features = screen_features("COMBAT", "kill the boss", 1080, 1920)
    # one-hot состояний (9+1) + размеры (2) + hash-бакеты (64)
    assert features.shape == (10 + 2 + 64,)
    assert features.dtype == np.float32


def test_train_reports_top1_top3() -> None:
    samples = _synthetic_samples()
    cloner = BehaviorCloner(CONFIG, _vocab())
    metrics = cloner.train(samples)
    assert metrics.n_train + metrics.n_val == len(samples)
    assert metrics.n_val >= 1
    assert 0.0 <= metrics.top1 <= 1.0
    assert metrics.top3 >= metrics.top1
    # Задача линейно разделима — ждём заметного качества.
    assert metrics.top1 >= 0.5
    assert "top-1" in metrics.render()


def test_predict_returns_vocab_actions() -> None:
    samples = _synthetic_samples()
    cloner = BehaviorCloner(CONFIG, _vocab())
    cloner.train(samples)
    top = cloner.predict(samples[0][0], top_k=3)
    assert len(top) == 3
    keys = {action.kind for action, _ in top}
    allowed = {ActionKind.TAP_ELEMENT, ActionKind.TAP_POINT, ActionKind.TYPE_TEXT}
    assert keys <= allowed | {ActionKind.FINISH, ActionKind.WAIT}
    probabilities = [prob for _, prob in top]
    assert probabilities == sorted(probabilities, reverse=True)
    assert sum(probabilities) <= 1.0001


def test_onnx_export_and_parity(tmp_path: Path) -> None:
    samples = _synthetic_samples()
    cloner = BehaviorCloner(CONFIG, _vocab())
    cloner.train(samples)
    onnx_path = cloner.export_onnx(tmp_path / "bc.onnx")
    assert onnx_path.is_file()

    predictor = OnnxPredictor(onnx_path, cloner.vocab)
    for features, _ in samples[:8]:
        torch_top = cloner.predict(features, top_k=1)[0][0]
        onnx_top = predictor.predict(features, top_k=1)[0][0]
        assert torch_top == onnx_top


def test_vocab_save_load_roundtrip(tmp_path: Path) -> None:
    vocab = _vocab()
    path = save_vocab(vocab, tmp_path / "vocab.json")
    restored = load_vocab(path)
    assert set(restored) == set(vocab)
    assert restored == vocab


def test_empty_vocab_rejected() -> None:
    import pytest

    with pytest.raises(ValueError):
        BehaviorCloner(CONFIG, {})


def test_too_few_samples_rejected() -> None:
    import pytest

    cloner = BehaviorCloner(CONFIG, _vocab())
    with pytest.raises(ValueError):
        cloner.train(_synthetic_samples(n=3))
