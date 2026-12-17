"""Человекоподобный джиттер координат и задержек (M2)."""

from __future__ import annotations

import random


class GaussianJitter:
    """Jitter: гауссово смещение координат + multiplicative разброс задержек.

    seed фиксирует детерминизм в тестах; на проде seed=None (системный RNG).
    """

    def __init__(
        self,
        *,
        tap_jitter_px: float = 6.0,
        delay_jitter_ratio: float = 0.25,
        seed: int | None = None,
        rng: random.Random | None = None,
    ) -> None:
        if tap_jitter_px < 0:
            raise ValueError("tap_jitter_px должен быть >= 0")
        if not 0 <= delay_jitter_ratio < 1:
            raise ValueError("delay_jitter_ratio должен быть в [0, 1)")
        self._px = tap_jitter_px
        self._ratio = delay_jitter_ratio
        self._rng = rng if rng is not None else random.Random(seed)

    def offset_xy(self, x: int, y: int) -> tuple[int, int]:
        dx = round(self._rng.gauss(0.0, self._px))
        dy = round(self._rng.gauss(0.0, self._px))
        # Экранные координаты не бывают отрицательными.
        return max(0, x + dx), max(0, y + dy)

    def delay_s(self, base_s: float) -> float:
        if base_s <= 0:
            return max(0.0, base_s)
        factor = 1.0 + self._rng.uniform(-self._ratio, self._ratio)
        return max(0.0, base_s * factor)


class NullJitter:
    """Без джиттера (тесты, отладка): координаты и задержки точны."""

    def offset_xy(self, x: int, y: int) -> tuple[int, int]:
        return x, y

    def delay_s(self, base_s: float) -> float:
        return base_s
