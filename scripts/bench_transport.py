#!/usr/bin/env python3
"""Замер шага транспорта: ПК-эмулятор vs телефон-хост (V4).

    python -m scripts.bench_transport --transport local_adb --iters 20
    python -m scripts.bench_transport --transport network_adb --iters 20

Меряет: screencap (мс), tap-цикл (мс/тап, включая input tap). Результат —
markdown-таблица; вписать в docs/transport-setup.md. Без доступного
устройства — честная ошибка и инструкция (шаг DoD — на машине).
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gameagent.config import ConfigError, load_config  # noqa: E402
from gameagent.control.transport import (  # noqa: E402
    ShizukuTransport,
    Transport,
    TransportError,
    build_transport,
)


def bench(transport: Transport, *, iters: int, tap_xy: tuple[int, int]) -> dict[str, float]:
    cap_times: list[float] = []
    for _ in range(iters):
        started = time.perf_counter()
        png = transport.screencap()
        cap_times.append((time.perf_counter() - started) * 1000.0)
        if not png:
            raise TransportError("screencap вернул пустые данные")

    tap_times: list[float] = []
    for index in range(iters):
        started = time.perf_counter()
        transport.tap(tap_xy[0] + index, tap_xy[1] + index)
        tap_times.append((time.perf_counter() - started) * 1000.0)

    return {
        "screencap_median_ms": statistics.median(cap_times),
        "screencap_p95_ms": sorted(cap_times)[max(0, int(len(cap_times) * 0.95) - 1)],
        "tap_median_ms": statistics.median(tap_times),
        "tap_p95_ms": sorted(tap_times)[max(0, int(len(tap_times) * 0.95) - 1)],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Замер транспорта (V4)")
    parser.add_argument("--transport", choices=("local_adb", "network_adb"), default=None)
    parser.add_argument("--iters", type=int, default=20)
    parser.add_argument("--tap-x", type=int, default=10)
    parser.add_argument("--tap-y", type=int, default=10)
    parser.add_argument("--config", type=Path, default=Path("configs/default.yaml"))
    parser.add_argument("--game", default=None, help="configs/<game>.yaml поверх базы")
    args = parser.parse_args(argv)

    try:
        if args.game:
            cfg = load_config(Path("configs") / f"{args.game}.yaml", base=args.config)
        else:
            cfg = load_config(base=args.config)
        if args.transport is not None:
            cfg = cfg.model_copy(
                update={"transport": cfg.transport.model_copy(update={"type": args.transport})}
            )
        transport = build_transport(cfg)
        if isinstance(transport, ShizukuTransport):
            print("shizuku: замер через реальный раннер — TODO(unknown)", file=sys.stderr)
            return 2
        client = getattr(transport, "client", None)
        if client is not None:
            client.connect()
        results = bench(transport, iters=args.iters, tap_xy=(args.tap_x, args.tap_y))
    except (ConfigError, TransportError, OSError) as exc:
        print(f"Замер недоступен: {exc}", file=sys.stderr)
        print(
            "Нужно устройство/эмулятор с включённым ADB (см. docs/transport-setup.md).",
            file=sys.stderr,
        )
        return 2

    print("| transport | итераций | screencap med/p95, мс | tap med/p95, мс |")
    print("|---|---:|---:|---:|")
    print(
        f"| {cfg.transport.type} | {args.iters} "
        f"| {results['screencap_median_ms']:.0f} / {results['screencap_p95_ms']:.0f} "
        f"| {results['tap_median_ms']:.0f} / {results['tap_p95_ms']:.0f} |"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
