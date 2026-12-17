"""Отчёт по траекториям: success rate первых N сессий (метрика до/после, V2.2)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

from gameagent.learning.storage import JsonlTrajectoryStore
from gameagent.models import Action, ActionKind, StepRecord, Trajectory


def _load_module() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts" / "metrics_report.py"
    spec = importlib.util.spec_from_file_location("metrics_report_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _trajectory(policy: str, started_at: float, *, success: bool, session: str) -> Trajectory:
    outcome = "reward_granted" if success else "timeout"
    steps = (
        StepRecord(
            timestamp=started_at,
            state="MENU",
            action=Action(kind=ActionKind.TAP_POINT, point=(1, 1)),
            outcome=outcome,
            reward=1.0 if success else -1.0,
            session_id=session,
            policy_version=policy,
        ),
    )
    return Trajectory(
        game_id="demo",
        offer_id=session,
        steps=steps,
        started_at=started_at,
        finished_at=started_at + 10,
        success=success,
        session_id=session,
        policy_version=policy,
    )


def test_first_n_success_rates_per_policy(tmp_path: Path) -> None:
    module = _load_module()
    store = JsonlTrajectoryStore(tmp_path)
    # policy-old: первые 2 из 3 успешны (третья — поздняя, не в первых N)
    store.save(_trajectory("old", 100.0, success=True, session="o1"))
    store.save(_trajectory("old", 200.0, success=True, session="o2"))
    store.save(_trajectory("old", 300.0, success=False, session="o3"))
    # policy-new: первые 2 — неуспешны
    store.save(_trajectory("new", 400.0, success=False, session="n1"))
    store.save(_trajectory("new", 500.0, success=False, session="n2"))
    store.save(_trajectory("new", 600.0, success=True, session="n3"))

    dataset = module.Dataset.load(tmp_path)
    rates = module.first_n_success_rates(dataset, 2)
    assert rates == {"old": 1.0, "new": 0.0}


def test_first_n_rejects_bad_n(tmp_path: Path) -> None:
    module = _load_module()
    dataset = module.Dataset.load(tmp_path)
    import pytest

    with pytest.raises(ValueError):
        module.first_n_success_rates(dataset, 0)
