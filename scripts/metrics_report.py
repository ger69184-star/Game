#!/usr/bin/env python3
"""Отчёт по траекториям: награды/успехи по полити build (V2.1, метрика BC).

    python -m scripts.metrics_report                 # data/trajectories/*.jsonl
    python -m scripts.metrics_report --archive        # + data/archive/*.parquet

Печатает markdown-таблицу: сессии, success rate, суммарная/средняя
награда, средняя длительность — разбивка по build_hash и policy_version.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gameagent.learning.dataset import Dataset  # noqa: E402
from gameagent.learning.storage import DEFAULT_TRAJECTORIES_DIR  # noqa: E402


def _load(args: argparse.Namespace) -> Dataset:
    if args.archive:
        rows = []
        archive = Path("data/archive")
        if archive.is_dir():
            for path in sorted(archive.glob("*.parquet")):
                rows.extend(Dataset.from_parquet(path).rows)
        fresh = Dataset.load(Path(args.trajectories))
        return Dataset([*rows, *fresh.rows])
    return Dataset.load(Path(args.trajectories))


def _report(dataset: Dataset) -> str:
    # группировка по сессии: session_id → агрегаты
    sessions: dict[str, dict[str, object]] = {}
    for row in dataset:
        key = row.session_id or f"{row.game_id}:{row.ts}"
        entry = sessions.setdefault(
            key,
            {
                "build": row.build_hash,
                "policy": row.policy_version,
                "reward": 0.0,
                "steps": 0,
                "first": row.ts,
                "last": row.ts,
                "success": False,
            },
        )
        entry["reward"] = float(entry["reward"]) + row.reward
        entry["steps"] = int(entry["steps"]) + 1
        entry["last"] = max(float(entry["last"]), row.ts)
        if row.outcome in {"reward_granted", "offer_completed"}:
            entry["success"] = True

    groups: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for entry in sessions.values():
        groups[(str(entry["build"]), str(entry["policy"]))].append(entry)

    lines = [
        "| build | policy | сессии | success rate | награда/сессия | шагов/сессия |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for (build, policy), entries in sorted(groups.items()):
        n = len(entries)
        successes = sum(1 for entry in entries if entry["success"])
        reward = sum(float(entry["reward"]) for entry in entries) / n
        steps = sum(int(entry["steps"]) for entry in entries) / n
        lines.append(
            f"| {build or '-'} | {policy or '-'} | {n} | {successes / n:.2f} "
            f"| {reward:.2f} | {steps:.1f} |"
        )
    if not sessions:
        lines.append("| - | - | 0 | - | - | - |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Отчёт по траекториям (V2.1)")
    parser.add_argument("--trajectories", default=str(DEFAULT_TRAJECTORIES_DIR))
    parser.add_argument("--archive", action="store_true", help="прибавить data/archive/*.parquet")
    args = parser.parse_args(argv)
    print(_report(_load(args)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
