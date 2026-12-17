"""Триаж лога: классификация, стабильные id, заготовки репро (V2.3)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType


def _load_module() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts" / "triage.py"
    spec = importlib.util.spec_from_file_location("triage_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _log_line(event: str, level: str = "error", **fields: object) -> str:
    return json.dumps({"level": level, "event": event, **fields}, ensure_ascii=False)


def test_classify_categories() -> None:
    module = _load_module()
    assert module.classify("capture_failed") == "perception"
    assert module.classify("ocr_error", "tesseract crashed") == "perception"
    assert module.classify("step_error", "adb_error: device offline") == "control"
    assert module.classify("action_invalid", "точка вне экрана") == "control"
    assert module.classify("no_policy", "state=MENU") == "planner"
    assert module.classify("self_healing", "stall:5xMENU") == "planner"
    assert module.classify("trajectory_save_failed") == "learning"
    assert module.classify("something_else") == "other"


def test_signature_id_stable_ignores_digits() -> None:
    module = _load_module()
    first = module.signature_id("control", "adb_error", "device offline 12345")
    second = module.signature_id("control", "adb_error", "device offline 99999")
    assert first == second
    assert len(first) == 8
    other = module.signature_id("control", "adb_error", "permission denied")
    assert other != first


def test_triage_counts_and_levels(tmp_path: Path) -> None:
    module = _load_module()
    log = tmp_path / "gameagent.log"
    log.write_text(
        "\n".join(
            [
                _log_line("step", level="info", state="MENU"),  # info — не инцидент
                _log_line("no_policy", level="warning", state="MENU"),
                _log_line("no_policy", level="warning", state="MENU"),
                _log_line("trajectory_save_failed", level="error", error="disk full"),
                "не json-строка",  # пропускается
            ]
        ),
        encoding="utf-8",
    )
    incidents = module.triage(log)
    assert len(incidents) == 2
    planner = next(item for item in incidents if item.category == "planner")
    assert planner.count == 2
    assert planner.event == "no_policy"
    learning = next(item for item in incidents if item.category == "learning")
    assert learning.count == 1


def test_triage_missing_log(tmp_path: Path) -> None:
    module = _load_module()
    import pytest

    with pytest.raises(FileNotFoundError):
        module.triage(tmp_path / "absent.log")


def test_write_repro_creates_runnable_stub(tmp_path: Path) -> None:
    module = _load_module()
    incident = module.Incident(
        id="deadbeef",
        category="control",
        event="adb_error",
        message="offline",
        count=3,
        sample={"level": "error", "event": "adb_error", "error": "offline"},
    )
    path = module.write_repro(incident, directory=tmp_path)
    assert path.name == "deadbeef.py"
    assert path.is_file()
    content = path.read_text(encoding="utf-8")
    assert "deadbeef" in content
    assert "TODO(unknown)" in content

    # Заготовка запускается и честно возвращает 1 (не воспроизведено).
    import subprocess

    result = subprocess.run([sys.executable, str(path)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 1

    # Идемпотентно: повторный вызов не перезаписывает.
    path.write_text("# marked\n", encoding="utf-8")
    module.write_repro(incident, directory=tmp_path)
    assert path.read_text(encoding="utf-8") == "# marked\n"


def test_cli_renders_table(tmp_path: Path, capsys: object) -> None:
    module = _load_module()
    log = tmp_path / "gameagent.log"
    log.write_text(_log_line("step_error", outcome="adb_error:x") + "\n", encoding="utf-8")
    code = module.main(["--log", str(log)])
    assert code == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert "control" in captured.out
    assert "scripts/repro/" in captured.out
