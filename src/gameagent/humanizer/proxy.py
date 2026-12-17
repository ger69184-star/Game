"""Прокси-водитель с человекоподобным поведением (V3).

Реализует InputDriver, оборачивает любой другой драйвер (AdbInputDriver):
задержки — логнормальные, прицеливание — гауссово смещение (σ = ratio ×
target_px), редкие промахи и «передумал», усталость сессии и ночное окно.
Все параметры — humanizer/config.yaml (стартовые, требуют калибровки).

Валидация входа НЕ здесь: её делает control/input.py::validate_action
(координаты в экране и т.п.) до вызова драйвера.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable
from datetime import datetime

from gameagent.control.interfaces import InputDriver
from gameagent.humanizer.config import HumanizerConfig


class HumanizerProxy(InputDriver):
    """Человекоподобная обёртка над InputDriver (прокси, не наследник ADB)."""

    def __init__(
        self,
        inner: InputDriver,
        config: HumanizerConfig,
        *,
        rng: random.Random | None = None,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], float] = time.time,
        session_started_at: float | None = None,
    ) -> None:
        self._inner = inner
        self._config = config
        self._rng = rng if rng is not None else random.Random(config.seed)
        self._sleep = sleep
        self._now = now
        self._session_started = session_started_at if session_started_at is not None else now()

    # --- задержки ----------------------------------------------------------
    def sample_delay_s(self) -> float:
        """Логнормальная задержка (медиана config) × усталость × ночь.

        Отдельный публичный метод — им же набирается выборка для
        KS-теста DoD без реального ввода.
        """
        cfg = self._config
        median = cfg.delay_median_ms / 1000.0
        delay = self._rng.lognormvariate(math.log(median), cfg.delay_sigma)
        if self._now() - self._session_started >= cfg.fatigue_after_s:
            delay *= cfg.fatigue_delay_factor
        hour = datetime.fromtimestamp(self._now()).hour
        if not (cfg.active_hour_start <= hour < cfg.active_hour_end):
            delay *= cfg.night_delay_factor
        return delay

    def _wait(self, extra_factor: float = 1.0) -> None:
        self._sleep(self.sample_delay_s() * extra_factor)

    # --- прицеливание/промахи ----------------------------------------------
    def _aim(self, x: int, y: int, *, miss: bool = False) -> tuple[int, int]:
        cfg = self._config
        sigma = cfg.aiming_sigma_ratio * cfg.target_px
        if miss:
            sigma *= 4.0  # «промах» мимо цели — в4σ и дальше
        ax = int(round(x + self._rng.gauss(0.0, sigma)))
        ay = int(round(y + self._rng.gauss(0.0, sigma)))
        return max(0, ax), max(0, ay)

    def _roll(self, probability: float) -> bool:
        return probability > 0 and self._rng.random() < probability

    # --- InputDriver -------------------------------------------------------
    def tap(self, x: int, y: int) -> None:
        cfg = self._config
        factor = 1.0
        if self._roll(cfg.hesitation_rate):
            factor = cfg.hesitation_delay_factor  # «передумал»: пауза ×2
        self._wait(factor)
        target = self._aim(x, y, miss=self._roll(cfg.miss_rate))
        self._inner.tap(*target)

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        cfg = self._config
        self._wait()
        start = self._aim(x1, y1, miss=self._roll(cfg.miss_rate))
        end = self._aim(x2, y2, miss=self._roll(cfg.miss_rate))
        self._inner.swipe(*start, *end, duration_ms)

    def type_text(self, text: str) -> None:
        self._wait()
        self._inner.type_text(text)

    def key(self, keycode: str) -> None:
        self._wait()
        self._inner.key(keycode)
