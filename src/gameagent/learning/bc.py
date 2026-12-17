"""Imitation learning: OCR-фичи + эмбеддинг экрана → действие (V2.1).

Пайплайн: скриншот → эмбеддинг (свертка/Linear) + табличные OCR-фичи
(one-hot состояния, размеры, текст) → скрытый слой → logits по словарю
действий. Обучение на PyTorch, инференс — через экспортированный ONNX.

Текст на экране кодируется hash-бакетами (детерминированно, без словаря
токенов): word → sha256 → индекс в [0, buckets).

Метрика: top-1 / top-3 accuracy на held-out выборке.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn

from gameagent.config import BcConfig
from gameagent.models import Action, action_from_dict, action_key

_STATE_VOCAB = (
    "MENU",
    "COMBAT",
    "SHOP",
    "REWARD",
    "AD",
    "LOADING",
    "UNKNOWN",
    "OFFERWALL",
    "DEADLOCK",
)
_TEXT_BUCKETS = 64


def text_features(text: str, buckets: int = _TEXT_BUCKETS) -> np.ndarray:
    """Hash-бакеты слов текста: детерминированный bag-of-words."""
    vec = np.zeros(buckets, dtype=np.float32)
    for word in text.lower().split():
        digest = hashlib.sha256(word.encode("utf-8")).digest()
        vec[digest[0] % buckets] += 1.0
    return vec


def state_index(state: str, vocab: Sequence[str] = _STATE_VOCAB) -> int:
    try:
        return list(vocab).index(state)
    except ValueError:
        return len(vocab)  # UNKNOWN/вне словаря — отдельная ячейка


def screen_features(
    state: str,
    screen_text: str,
    screen_w: int,
    screen_h: int,
) -> np.ndarray:
    """Фичи одного состояния: one-hot состояния + размеры + hash-текст."""
    state_vec = np.zeros(len(_STATE_VOCAB) + 1, dtype=np.float32)
    state_vec[state_index(state)] = 1.0
    sizes = np.array([screen_w / 10_000.0, screen_h / 10_000.0], dtype=np.float32)
    return np.concatenate([state_vec, sizes, text_features(screen_text)])


def action_vocab(actions: Sequence[Action]) -> dict[str, Action]:
    """Словарь действий: action_key → действие (стабильный порядок)."""
    vocab: dict[str, Action] = {}
    for action in actions:
        vocab.setdefault(action_key(action), action)
    return vocab


class _BcNet(nn.Module):
    f_mean: torch.Tensor
    f_std: torch.Tensor

    def __init__(self, feature_dim: int, num_actions: int, config: BcConfig) -> None:
        super().__init__()
        # Нормализация внутри графа — чтобы ONNX-инференсу не нужны mean/std.
        self.register_buffer("f_mean", torch.zeros(feature_dim))
        self.register_buffer("f_std", torch.ones(feature_dim))
        self.net = nn.Sequential(
            nn.Linear(feature_dim, config.hidden_dim),
            nn.ReLU(),
            nn.Linear(config.hidden_dim, config.hidden_dim),
            nn.ReLU(),
            nn.Linear(config.hidden_dim, num_actions),
        )

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        normalized = (features - self.f_mean) / self.f_std
        logits: torch.Tensor = self.net(normalized)
        return logits


@dataclass(frozen=True, slots=True)
class BcMetrics:
    top1: float
    top3: float
    n_train: int
    n_val: int

    def render(self) -> str:
        top3 = f", top-3 {self.top3:.3f}" if self.n_val > 0 else ""
        return f"top-1 {self.top1:.3f}{top3} (val={self.n_val}, train={self.n_train})"


class BehaviorCloner:
    """Модель BC + её ONNX-дубликат для инференса без PyTorch."""

    def __init__(self, config: BcConfig, vocab: Mapping[str, Action]) -> None:
        if not vocab:
            raise ValueError("словарь действий пуст")
        self.config = config
        self.vocab = dict(vocab)
        self._keys = list(self.vocab)
        self._net = _BcNet(
            feature_dim=_feature_dim(),
            num_actions=len(self._keys),
            config=config,
        )
        self._feature_mean: np.ndarray | None = None
        self._feature_std: np.ndarray | None = None

    # --- данные -----------------------------------------------------------
    @staticmethod
    def features_and_labels(
        samples: Sequence[tuple[np.ndarray, Action]],
        vocab: Mapping[str, Action],
    ) -> tuple[np.ndarray, np.ndarray]:
        x = np.stack([sample[0] for sample in samples])
        labels = np.array(
            [list(vocab).index(action_key(sample[1])) for sample in samples],
            dtype=np.int64,
        )
        return x, labels

    def _fit_normalization(self, x: np.ndarray) -> None:
        """Запомнить mean/std обучающей выборки в буферах модели."""
        mean = x.mean(axis=0)
        std = x.std(axis=0) + 1e-6
        self._feature_mean = mean
        self._feature_std = std
        with torch.no_grad():
            self._net.f_mean.copy_(torch.from_numpy(mean.astype(np.float32)))
            self._net.f_std.copy_(torch.from_numpy(std.astype(np.float32)))

    # --- обучение ---------------------------------------------------------
    def train(
        self,
        samples: Sequence[tuple[np.ndarray, Action]],
        *,
        val_fraction: float | None = None,
    ) -> BcMetrics:
        """Обучить на (фича, действие); возвращает top-1/top-3 на held-out."""
        if len(samples) < 4:
            raise ValueError("нужно >= 4 примеров для train/val")
        config = self.config
        rng = np.random.default_rng(config.seed)
        indices = rng.permutation(len(samples))
        val_split = config.val_split if val_fraction is None else val_fraction
        n_val = max(1, int(len(samples) * val_split))
        val_idx, train_idx = indices[:n_val], indices[n_val:]

        train_samples = [samples[i] for i in train_idx]
        val_samples = [samples[i] for i in val_idx]
        x_train, y_train = self.features_and_labels(train_samples, self.vocab)
        x_val, y_val = self.features_and_labels(val_samples, self.vocab)
        self._fit_normalization(x_train)

        torch.manual_seed(config.seed)
        optimizer = torch.optim.Adam(self._net.parameters(), lr=config.lr)
        loss_fn = nn.CrossEntropyLoss()
        xt = torch.from_numpy(x_train)
        yt = torch.from_numpy(y_train)
        dataset_len = len(x_train)

        self._net.train()
        for _ in range(config.epochs):
            order = torch.randperm(dataset_len)
            for start in range(0, dataset_len, config.batch_size):
                batch = order[start : start + config.batch_size]
                optimizer.zero_grad()
                logits = self._net(xt[batch])
                loss = loss_fn(logits, yt[batch])
                loss.backward()
                optimizer.step()

        top1, top3 = self._evaluate(x_val, y_val)
        return BcMetrics(
            top1=top1,
            top3=top3,
            n_train=dataset_len,
            n_val=len(val_samples),
        )

    def _evaluate(self, x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
        if len(x) == 0:
            return 0.0, 0.0
        self._net.eval()
        with torch.no_grad():
            logits = self._net(torch.from_numpy(x))
            k = min(3, logits.shape[1])
            topk = logits.topk(k, dim=1).indices.numpy()
        top1 = float(np.mean(topk[:, 0] == y))
        top3 = float(np.mean([y[i] in topk[i] for i in range(len(y))]))
        return top1, top3

    # --- инференс ---------------------------------------------------------
    def predict(self, features: np.ndarray, top_k: int = 1) -> list[tuple[Action, float]]:
        """Топ-k действий по вероятности (нормализация — внутри графа)."""
        x = np.asarray(features, dtype=np.float32).reshape(1, -1)
        self._net.eval()
        with torch.no_grad():
            logits = self._net(torch.from_numpy(x))
            probs = torch.softmax(logits, dim=1).numpy()[0]
        order = np.argsort(probs)[::-1][: max(1, top_k)]
        return [(self.vocab[self._keys[i]], float(probs[i])) for i in order]

    # --- ONNX -------------------------------------------------------------
    def export_onnx(self, path: Path | str) -> Path:
        """Экспорт в ONNX (opset из конфига); инференс — OnnxPredictor."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        dummy = torch.zeros(1, _feature_dim())
        torch.onnx.export(
            self._net,
            (dummy,),
            str(target),
            input_names=["features"],
            output_names=["logits"],
            dynamo=False,
            opset_version=self.config.onnx_opset,
        )
        return target

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(self._keys)


class OnnxPredictor:
    """Инференс ONNX-модели: фичи → топ-k действий."""

    def __init__(self, onnx_path: Path | str, vocab: Mapping[str, Action]) -> None:
        import onnxruntime as ort

        self._session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.vocab = dict(vocab)
        self._keys = list(self.vocab)

    def predict(self, features: np.ndarray, *, top_k: int = 1) -> list[tuple[Action, float]]:
        """Сырые фичи → топ-k (нормализация зашита в ONNX-граф)."""
        x = np.asarray(features, dtype=np.float32).reshape(1, -1)
        outputs = self._session.run(None, {"features": x})[0]
        probs = _softmax(outputs[0])
        order = np.argsort(probs)[::-1][: max(1, top_k)]
        return [(self.vocab[self._keys[i]], float(probs[i])) for i in order]


def _softmax(values: np.ndarray) -> np.ndarray:
    shifted = values - values.max()
    exp = np.exp(shifted)
    result: np.ndarray = exp / exp.sum()
    return result


def _feature_dim() -> int:
    return len(_STATE_VOCAB) + 1 + 2 + _TEXT_BUCKETS


def save_vocab(vocab: Mapping[str, Action], path: Path | str) -> Path:
    from gameagent.models import action_to_dict

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {key: action_to_dict(action) for key, action in vocab.items()}
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_vocab(path: Path | str) -> dict[str, Action]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return {key: action_from_dict(value) for key, value in payload.items()}
