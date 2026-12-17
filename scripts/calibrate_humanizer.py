#!/usr/bin/env python3
"""Калибровка humanizer и DoD-сравнение (V3).

    # подгонка задержек под журнал (logs/human/<date>.jsonl или любой JSONL
    # с полями ts/action_type/x/y):
    python -m scripts.calibrate_humanizer --fit logs/human/2026-12-17.jsonl
    python -m scripts.calibrate_humanizer --fit ... --write humanizer/config.yaml

    # DoD: три метрики (KS / энтропия координат / n-граммы) между референсом
    # и кандидатом, сгенерированным из текущего конфига прокси:
    python -m scripts.calibrate_humanizer --compare reference.jsonl
    # exit 0 — сошлись (пороги из humanizer/config.yaml), 1 — нет.

Решение 2026-12-17: F9-лог человека для BC не пишем; референсом для
humanizer может служить любой JSONL с ts/действиями (в т.ч. записанный
на другом прогоне).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gameagent.humanizer import (  # noqa: E402
    HumanizerConfig,
    HumanizerProxy,
    compare,
    load_humanizer_config,
)
from gameagent.humanizer.metrics import lognormal_params  # noqa: E402

_ACTION_MAP = {"click": "tap", "long_press": "tap", "swipe": "swipe", "back": "key", "key": "key"}


def _f(record: dict[str, object], key: str, default: float = 0.0) -> float:
    value = record.get(key, default)
    return float(value) if isinstance(value, (int, float)) else default


def load_records(path: Path) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            if isinstance(record, dict) and "ts" in record:
                records.append(record)
    records.sort(key=lambda item: _f(item, "ts"))
    return records


def delays_from(records: list[dict[str, object]]) -> list[float]:
    """Задержки между действиями (diff ts), только положительные."""
    return [
        _f(b, "ts") - _f(a, "ts")
        for a, b in zip(records, records[1:], strict=False)
        if _f(b, "ts") > _f(a, "ts")
    ]


class _Recorder:
    """InputDriver-запись координат + sleep-запись задержек (без сна)."""

    def __init__(self) -> None:
        self.taps: list[tuple[float, float]] = []
        self.actions: list[str] = []
        self.delays: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.delays.append(seconds)

    def tap(self, x: int, y: int) -> None:
        self.taps.append((float(x), float(y)))
        self.actions.append("tap")

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        del duration_ms
        self.taps.append((float(x1), float(y1)))
        self.actions.append("swipe")

    def type_text(self, text: str) -> None:
        del text
        self.actions.append("type")

    def key(self, keycode: str) -> None:
        del keycode
        self.actions.append("key")


def generate_candidate(config: HumanizerConfig, records: list[dict[str, object]]) -> _Recorder:
    """Прогнать действия референса через HumanizerProxy (без реального ввода)."""
    recorder = _Recorder()
    proxy = HumanizerProxy(recorder, config, sleep=recorder.sleep)
    for record in records:
        action_type = str(record.get("action_type", "click"))
        x = int(_f(record, "x"))
        y = int(_f(record, "y"))
        kind = _ACTION_MAP.get(action_type, "tap")
        if kind == "tap":
            proxy.tap(x, y)
        elif kind == "swipe":
            proxy.swipe(x, y, x, y, 300)
        elif kind == "key":
            proxy.key("KEYCODE_BACK")
        else:
            proxy.type_text("")
    return recorder


def fit(path: Path, *, write: Path | None) -> int:
    records = load_records(path)
    delays = delays_from(records)
    if len(delays) < 2:
        print(f"нужно >= 2 задержек в {path} (записей: {len(records)})", file=sys.stderr)
        return 2
    mu, sigma = lognormal_params(delays)
    median_ms = math.exp(mu) * 1000.0
    print(f"выборка: n={len(delays)}")
    print(f"delay_median_ms: {median_ms:.0f}  (μ={mu:.4f})")
    print(f"delay_sigma:     {sigma:.3f}")
    if write is None:
        print("(--write humanizer/config.yaml — записать в конфиг)")
        return 0
    config = load_humanizer_config(write if write.is_file() else None)
    updated = config.model_copy(
        update={"delay_median_ms": round(median_ms, 1), "delay_sigma": round(sigma, 3)}
    )
    lines = [
        line for line in (Path("humanizer/config.yaml").read_text(encoding="utf-8").splitlines())
    ]
    for key in ("delay_median_ms", "delay_sigma"):
        value = getattr(updated, key)
        for index, line in enumerate(lines):
            if line.startswith(f"{key}:"):
                lines[index] = f"{key}: {value}  # калибровка {path.name}"
    write.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"записано: {write}")
    return 0


def do_compare(reference_path: Path, *, config_path: Path | None) -> int:
    config = load_humanizer_config(config_path)
    reference = load_records(reference_path)
    if len(reference) < 4:
        print(f"для сравнения нужно >= 4 действий в {reference_path}", file=sys.stderr)
        return 2
    candidate = generate_candidate(config, reference)
    ref_delays = delays_from(reference)
    ref_taps = [(_f(record, "x"), _f(record, "y")) for record in reference]
    ref_actions = [_ACTION_MAP.get(str(r.get("action_type", "click")), "tap") for r in reference]
    report = compare(
        reference_delays=ref_delays,
        candidate_delays=candidate.delays,
        reference_taps=ref_taps,
        candidate_taps=candidate.taps,
        reference_actions=ref_actions,
        candidate_actions=candidate.actions,
        ks_alpha=config.ks_alpha,
        entropy_tolerance=config.entropy_tolerance,
        ngram_min_overlap=config.ngram_min_overlap,
    )
    print(report.render())
    if report.passed:
        print("DoD humanizer: СОШЛОСЬ")
        return 0
    print("DoD humanizer: НЕ сошлось — калибровать (--fit) или править конфиг")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Калибровка и DoD humanizer (V3)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--fit", type=Path, help="JSONL с ts/действиями → медиана/σ")
    group.add_argument("--compare", type=Path, help="референс-JSONL → три метрики DoD")
    parser.add_argument("--write", type=Path, help="куда записать (--fit)")
    parser.add_argument("--config", type=Path, help="путь к humanizer/config.yaml")
    args = parser.parse_args(argv)
    if args.fit is not None:
        return fit(args.fit, write=args.write)
    assert args.compare is not None
    return do_compare(args.compare, config_path=args.config)


if __name__ == "__main__":
    raise SystemExit(main())
