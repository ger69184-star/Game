"""Метрики DoD humanizer (V3): KS-тест, энтропия координат, n-граммы.

Все три должны «сходиться» между человеком и прокси — пороги из
humanizer/config.yaml (ks_alpha, entropy_tolerance, ngram_min_overlap);
таблица — docs/metrics/humanizer_dod.md.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True, slots=True)
class DodReport:
    """Результат трёх проверок DoD; passed — все три сошлись."""

    ks_statistic: float
    ks_pvalue: float
    ks_pass: bool
    entropy_reference: float
    entropy_candidate: float
    entropy_pass: bool
    ngram_overlap: float
    ngram_pass: bool

    @property
    def passed(self) -> bool:
        return self.ks_pass and self.entropy_pass and self.ngram_pass

    def render(self) -> str:
        return (
            f"KS: stat={self.ks_statistic:.3f} p={self.ks_pvalue:.3f} "
            f"{'PASS' if self.ks_pass else 'FAIL'}; "
            f"энтропия: ref={self.entropy_reference:.3f} cand={self.entropy_candidate:.3f} "
            f"{'PASS' if self.entropy_pass else 'FAIL'}; "
            f"n-граммы: overlap={self.ngram_overlap:.3f} "
            f"{'PASS' if self.ngram_pass else 'FAIL'}"
        )


def ks_delays(reference: Sequence[float], candidate: Sequence[float]) -> tuple[float, float]:
    """KS-тест двух выборок задержек → (статистика, p-value)."""
    if len(reference) < 2 or len(candidate) < 2:
        raise ValueError("для KS нужно >= 2 значений в каждой выборке")
    result = stats.ks_2samp(np.asarray(reference, dtype=float), np.asarray(candidate, dtype=float))
    return float(result.statistic), float(result.pvalue)


def coordinate_entropy(points: Sequence[tuple[float, float]], *, bins: int = 32) -> float:
    """Энтропия 2D-гистограммы координат (биты); пустая выборка — 0."""
    if not points:
        return 0.0
    xs = np.array([point[0] for point in points], dtype=float)
    ys = np.array([point[1] for point in points], dtype=float)
    hist, _xedges, _yedges = np.histogram2d(xs, ys, bins=bins)
    total = hist.sum()
    if total == 0:
        return 0.0
    probabilities = hist[hist > 0] / total
    return float(-np.sum(probabilities * np.log2(probabilities)))


def ngram_overlap(reference: Sequence[str], candidate: Sequence[str], *, n: int = 3) -> float:
    """Доля n-грамм кандида, встречающихся в референсе (0..1)."""
    if len(candidate) < n:
        return 0.0
    ref_grams = {tuple(reference[i : i + n]) for i in range(max(0, len(reference) - n + 1))}
    cand_grams = [tuple(candidate[i : i + n]) for i in range(len(candidate) - n + 1)]
    if not cand_grams:
        return 0.0
    hits = sum(1 for gram in cand_grams if gram in ref_grams)
    return hits / len(cand_grams)


def compare(
    *,
    reference_delays: Sequence[float],
    candidate_delays: Sequence[float],
    reference_taps: Sequence[tuple[float, float]],
    candidate_taps: Sequence[tuple[float, float]],
    reference_actions: Sequence[str],
    candidate_actions: Sequence[str],
    ks_alpha: float = 0.05,
    entropy_tolerance: float = 0.15,
    ngram_min_overlap: float = 0.4,
) -> DodReport:
    """Свести три метрики DoD к единому вердикту."""
    ks_stat, ks_p = ks_delays(reference_delays, candidate_delays)
    entropy_ref = coordinate_entropy(reference_taps)
    entropy_cand = coordinate_entropy(candidate_taps)
    if entropy_ref > 0:
        entropy_diff = abs(entropy_cand - entropy_ref) / entropy_ref
    else:
        entropy_diff = abs(entropy_cand - entropy_ref)
    overlap = ngram_overlap(reference_actions, candidate_actions)
    return DodReport(
        ks_statistic=ks_stat,
        ks_pvalue=ks_p,
        ks_pass=ks_p >= ks_alpha,
        entropy_reference=entropy_ref,
        entropy_candidate=entropy_cand,
        entropy_pass=entropy_diff <= entropy_tolerance,
        ngram_overlap=overlap,
        ngram_pass=overlap >= ngram_min_overlap,
    )


def lognormal_params(samples: Sequence[float]) -> tuple[float, float]:
    """Оценка (mu, sigma) логнормали через log-выборку (для калибровки)."""
    if len(samples) < 2:
        raise ValueError("нужно >= 2 значений")
    logged = [math.log(value) for value in samples if value > 0]
    if len(logged) < 2:
        raise ValueError("нужно >= 2 положительных значений")
    mean = sum(logged) / len(logged)
    variance = sum((value - mean) ** 2 for value in logged) / (len(logged) - 1)
    return mean, math.sqrt(variance)


def ngram_entropy_debug(actions: Sequence[str], *, n: int = 3) -> float:
    """Энтропия n-грамм действий (диагностика разнообразия паттернов)."""
    if len(actions) < n:
        return 0.0
    grams = Counter(tuple(actions[i : i + n]) for i in range(len(actions) - n + 1))
    total = sum(grams.values())
    return -sum((count / total) * math.log2(count / total) for count in grams.values())
