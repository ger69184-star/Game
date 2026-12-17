"""Humanizer V3: конфиг, прокси (задержки/промахи/окно), метрики DoD."""

from __future__ import annotations

import math
import random
from datetime import datetime
from pathlib import Path

from gameagent.humanizer import (
    HumanizerConfig,
    HumanizerProxy,
    compare,
    load_humanizer_config,
)
from gameagent.humanizer.metrics import (
    coordinate_entropy,
    ks_delays,
    lognormal_params,
    ngram_overlap,
)

_NOON = datetime(2023, 11, 14, 12, 0, 0).timestamp()  # час 12 — дневное окно

# --- конфиг -----------------------------------------------------------------


def test_load_default_config_from_repo() -> None:
    config = load_humanizer_config()
    assert config.enabled is True
    assert config.delay_median_ms == 350.0
    assert config.delay_sigma == 0.55
    assert config.aiming_sigma_ratio == 0.15


def test_load_missing_file_returns_defaults(tmp_path: Path) -> None:
    config = load_humanizer_config(tmp_path / "absent.yaml")
    assert config == HumanizerConfig()


def test_load_custom_yaml(tmp_path: Path) -> None:
    path = tmp_path / "config.yaml"
    path.write_text("delay_median_ms: 420\nmiss_rate: 0.05\n", encoding="utf-8")
    config = load_humanizer_config(path)
    assert config.delay_median_ms == 420.0
    assert config.miss_rate == 0.05


# --- прокси -----------------------------------------------------------------


class _Inner:
    def __init__(self) -> None:
        self.taps: list[tuple[int, int]] = []
        self.swipes: list[tuple[int, int, int, int, int]] = []
        self.typed: list[str] = []
        self.keys: list[str] = []

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        self.swipes.append((x1, y1, x2, y2, duration_ms))

    def type_text(self, text: str) -> None:
        self.typed.append(text)

    def key(self, keycode: str) -> None:
        self.keys.append(keycode)


class _ScriptedRng(random.Random):
    """RNG с подстановкой значений: random()/gauss()/lognormvariate()."""

    def __init__(
        self,
        *,
        random_values: list[float] | None = None,
        gauss_values: list[float] | None = None,
        lognormal_value: float = 0.4,
    ) -> None:
        super().__init__(0)
        self._randoms = list(random_values or [])
        self._gausses = list(gauss_values or [])
        self._lognormal = lognormal_value

    def random(self) -> float:
        if self._randoms:
            return self._randoms.pop(0)
        return 0.999  # по умолчанию — ничего не срабатывает

    def gauss(self, mu: float = 0.0, sigma: float = 1.0) -> float:
        if self._gausses:
            return mu + self._gausses.pop(0) * sigma
        return mu

    def lognormvariate(self, mu: float, sigma: float) -> float:
        del sigma
        return math.exp(mu) * self._lognormal  # фиксированная базовая задержка


def _proxy(
    inner: _Inner,
    config: HumanizerConfig | None = None,
    *,
    rng: random.Random | None = None,
    now: float = _NOON,
    started_at: float | None = None,
) -> tuple[HumanizerProxy, list[float]]:
    delays: list[float] = []
    proxy = HumanizerProxy(
        inner,
        config or HumanizerConfig(seed=1),
        rng=rng,
        sleep=delays.append,
        now=lambda: now,
        session_started_at=started_at if started_at is not None else now,
    )
    return proxy, delays


def test_lognormal_delay_statistics() -> None:
    """Выборка задержек: медиана ≈350мс, σ_ln ≈0.55 (ТЗ-порог ±10%)."""
    proxy, _ = _proxy(_Inner(), HumanizerConfig(seed=42))
    samples = [proxy.sample_delay_s() for _ in range(2000)]
    samples.sort()
    median = samples[len(samples) // 2]
    assert 0.35 * 0.9 <= median <= 0.35 * 1.1
    mu, sigma = lognormal_params(samples)
    assert abs(sigma - 0.55) < 0.1
    assert abs(math.exp(mu) - median) < 0.02


def test_night_window_multiplies_delay() -> None:
    """Вне 8–23 задержка ровно ×night_delay_factor (тот же RNG-поток)."""
    night_ts = datetime(2023, 11, 14, 3, 0, 0).timestamp()
    night, _ = _proxy(_Inner(), now=night_ts, rng=random.Random(7))
    day, _ = _proxy(_Inner(), now=_NOON, rng=random.Random(7))
    assert datetime.fromtimestamp(night_ts).hour == 3
    assert math.isclose(night.sample_delay_s(), day.sample_delay_s() * 1.5, rel_tol=1e-9)


def test_fatigue_multiplies_delay() -> None:
    now = 1_700_000_000.0
    fresh, _ = _proxy(_Inner(), now=now, rng=random.Random(9), started_at=now)
    tired, _ = _proxy(_Inner(), now=now, rng=random.Random(9), started_at=now - 4000.0)
    assert math.isclose(tired.sample_delay_s(), fresh.sample_delay_s() * 1.3, rel_tol=1e-9)


def test_miss_shifts_tap_and_inner_still_called() -> None:
    """Промах: смещение 4σ; тап ВСЕГДА доходит до inner (не отменяется)."""
    inner = _Inner()
    rng = _ScriptedRng(
        random_values=[0.0],  # miss-roll срабатывает
        gauss_values=[1.0, 0.0],  # смещение +1σ (σ уже ×4 при промахе)
        lognormal_value=0.4,
    )
    config = HumanizerConfig(seed=1, hesitation_rate=0.0, miss_rate=0.5)
    proxy, delays = _proxy(inner, config, rng=rng)
    proxy.tap(1000, 1000)
    assert len(inner.taps) == 1
    x, y = inner.taps[0]
    sigma = config.aiming_sigma_ratio * config.target_px
    # gauss → +1σ... для промаха σ умножается на4 → смещение 4σ по x
    assert x == round(1000 + 4 * sigma)
    assert delays, "задержка должна записаться до тапа"


def test_hesitation_doubles_delay() -> None:
    inner = _Inner()
    rng = _ScriptedRng(
        random_values=[0.0],  # hesitation срабатывает; miss выключен
        gauss_values=[0.0, 0.0],
        lognormal_value=0.5,
    )
    config = HumanizerConfig(seed=1, hesitation_rate=0.5, miss_rate=0.0)
    proxy, delays = _proxy(inner, config, rng=rng)
    proxy.tap(10, 10)
    # базовая задержка: exp(ln(0.35)) * 0.5 = 0.175; hesitation ×2 → 0.35
    assert math.isclose(delays[0], 0.35, rel_tol=1e-9)


def test_pass_through_operations() -> None:
    inner = _Inner()
    proxy, delays = _proxy(inner)
    proxy.type_text("hello")
    proxy.key("KEYCODE_BACK")
    proxy.swipe(10, 10, 50, 50, 300)
    assert inner.typed == ["hello"]
    assert inner.keys == ["KEYCODE_BACK"]
    assert len(inner.swipes) == 1
    assert len(delays) == 3


# --- метрики DoD ------------------------------------------------------------


def test_ks_identical_and_different() -> None:
    same_a = [0.3, 0.35, 0.4, 0.32, 0.38] * 20
    stat_same, p_same = ks_delays(same_a, list(same_a))
    assert p_same > 0.9
    stat_diff, p_diff = ks_delays(same_a, [1.5, 1.6, 1.7, 1.8] * 25)
    assert stat_diff > stat_same
    assert p_diff < 0.01


def test_entropy_and_ngram() -> None:
    points = [(float(i % 10), float(i // 10)) for i in range(100)]
    assert coordinate_entropy(points) > 0
    assert coordinate_entropy([]) == 0.0
    seq = ["a", "b", "c", "a", "b", "c", "a", "b"]
    assert ngram_overlap(seq, list(seq)) == 1.0
    assert ngram_overlap(seq, ["x", "y", "z"]) == 0.0


def test_compare_self_is_pass() -> None:
    delays = [0.3, 0.35, 0.4, 0.33] * 25
    taps = [(100.0, 200.0), (300.0, 400.0), (150.0, 250.0)] * 30
    actions = ["tap", "swipe", "tap", "key"] * 15
    report = compare(
        reference_delays=delays,
        candidate_delays=list(delays),
        reference_taps=taps,
        candidate_taps=list(taps),
        reference_actions=actions,
        candidate_actions=list(actions),
    )
    assert report.passed, report.render()
    assert report.ks_pvalue > 0.9
    assert report.ngram_overlap == 1.0
