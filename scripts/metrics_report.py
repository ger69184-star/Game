#!/usr/bin/env python3
"""Отчёт по траекториям: награды/успехи по build и политике (V2.1/V2.2).

    python -m scripts.metrics_report                 # logs/trajectories/*.jsonl
    python -m scripts.metrics_report --archive        # + data/archive/*.parquet
    python -m scripts.metrics_report --first-n 10     # success rate первых
                                                      # 10 сессий (до/после, V2.2)

Печатает markdown-таблицу: сессии, success rate, суммарная/средняя
награда, средняя длительность — разбивка по build_hash и policy_version.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gameagent.learning.dataset import Dataset, StepRow  # noqa: E402
from gameagent.learning.reward import is_dirty_outcome  # noqa: E402
from gameagent.learning.storage import DEFAULT_TRAJECTORIES_DIR  # noqa: E402

_SUCCESS_OUTCOMES = frozenset({"reward_granted", "offer_completed"})


@dataclass
class _Session:
    build: str
    policy: str
    reward: float = 0.0
    steps: int = 0
    first: float = field(default=0.0)
    last: float = field(default=0.0)
    success: bool = False
    clean: bool = True  # ни одного сбоя ввода/залипания (метрика V5)


def _sessions(dataset: Dataset) -> dict[str, _Session]:
    """Агрегация шагов → сессии (session_id; fallback — game:ts)."""
    sessions: dict[str, _Session] = {}
    for row in dataset:
        key = row.session_id or f"{row.game_id}:{row.ts}"
        entry = sessions.get(key)
        if entry is None:
            entry = _Session(build=row.build_hash, policy=row.policy_version, first=row.ts)
            sessions[key] = entry
        entry.reward += row.reward
        entry.steps += 1
        entry.last = max(entry.last, row.ts)
        if row.outcome in _SUCCESS_OUTCOMES:
            entry.success = True
        if is_dirty_outcome(row.outcome):
            entry.clean = False
    return sessions


def _load(args: argparse.Namespace) -> Dataset:
    if args.archive:
        rows: list[StepRow] = []
        archive = Path("data/archive")
        if archive.is_dir():
            for path in sorted(archive.glob("*.parquet")):
                rows.extend(Dataset.from_parquet(path).rows)
        fresh = Dataset.load(Path(args.trajectories))
        return Dataset([*rows, *fresh.rows])
    return Dataset.load(Path(args.trajectories))


def first_n_success_rates(dataset: Dataset, n: int) -> dict[str, float]:
    """Success rate первых N сессий по каждой политике (метрика «до/после», V2.2)."""
    if n < 1:
        raise ValueError("n должен быть >= 1")
    by_policy: dict[str, list[_Session]] = defaultdict(list)
    for session in _sessions(dataset).values():
        by_policy[session.policy].append(session)
    rates: dict[str, float] = {}
    for policy, entries in by_policy.items():
        entries.sort(key=lambda item: item.first)
        head = entries[:n]
        rates[policy] = sum(1 for item in head if item.success) / len(head)
    return rates


def _report(dataset: Dataset) -> str:
    sessions = _sessions(dataset)
    groups: dict[tuple[str, str], list[_Session]] = defaultdict(list)
    for session in sessions.values():
        groups[(session.build, session.policy)].append(session)

    lines = [
        "| build | policy | сессии | success rate | чистых | награда/сессия | шагов/сессия |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for (build, policy), entries in sorted(groups.items()):
        n = len(entries)
        successes = sum(1 for entry in entries if entry.success)
        clean = sum(1 for entry in entries if entry.clean)
        reward = sum(entry.reward for entry in entries) / n
        steps = sum(entry.steps for entry in entries) / n
        lines.append(
            f"| {build or '-'} | {policy or '-'} | {n} | {successes / n:.2f} "
            f"| {clean / n:.2f} | {reward:.2f} | {steps:.1f} |"
        )
    if not sessions:
        lines.append("| - | - | 0 | - | - | - | - |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Отчёт по траекториям (V2.1/V2.2)")
    parser.add_argument("--trajectories", default=str(DEFAULT_TRAJECTORIES_DIR))
    parser.add_argument("--archive", action="store_true", help="прибавить data/archive/*.parquet")
    parser.add_argument(
        "--first-n",
        type=int,
        default=None,
        metavar="N",
        help="success rate первых N сессий по политике (метрика «до/после», V2.2)",
    )
    args = parser.parse_args(argv)
    dataset = _load(args)
    print(_report(dataset))
    if args.first_n is not None:
        print(f"\n## Первые {args.first_n} сессий по политике (до/после)")
        print("| policy | success rate |")
        print("|---|---:|")
        for policy, rate in sorted(first_n_success_rates(dataset, args.first_n).items()):
            print(f"| {policy or '-'} | {rate:.2f} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
