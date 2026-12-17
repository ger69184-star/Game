"""Тесты сборки агента и CLI run-offer (моки вместо эмулятора)."""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from gameagent.config import AppConfig, load_config
from gameagent.models import Frame, OcrToken, Trajectory
from gameagent.offer_runner import (
    RunnerError,
    build_executor,
    game_config_path,
    main,
    run_offer,
)

GAME_YAML = """
game:
  id: testgame
  package: com.example.testgame
  offer_goal: Дойти до completed
  states: [menu, level_complete]
  state_keywords:
    menu: [play]
    level_complete: [victory]
  policy:
    menu: {kind: tap_point, point: [100, 200]}
    level_complete: {kind: finish}
  reward_keywords: [reward granted]
"""


class FakeAdb:
    def __init__(self) -> None:
        self.connected = False
        self.shell_calls: list[list[str]] = []

    def connect(self) -> None:
        self.connected = True

    def is_connected(self) -> bool:
        return self.connected

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        self.shell_calls.append(list(args))
        return ""

    def screencap(self) -> bytes:
        import struct

        return (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">II", 1080, 2400)
            + b"\x00" * 16
        )


class QueueOcr:
    def __init__(self, batches: list[list[OcrToken]]) -> None:
        self._batches = batches
        self._index = 0

    def run(self, frame: Frame) -> Sequence[OcrToken]:
        batch = self._batches[min(self._index, len(self._batches) - 1)]
        self._index += 1
        return batch


class MemoryStore:
    def __init__(self) -> None:
        self.saved: list[Trajectory] = []

    def save(self, trajectory: Trajectory) -> None:
        self.saved.append(trajectory)

    def list(self, *, game_id: str | None = None, limit: int = 100) -> Sequence[Trajectory]:
        return ()


def _token(text: str) -> OcrToken:
    return OcrToken(text=text, confidence=0.9, bbox=(0, 0, 1, 1))


def _cfg(tmp_path: Path) -> AppConfig:
    game_file = tmp_path / "testgame.yaml"
    game_file.write_text(GAME_YAML, encoding="utf-8")
    return load_config(game_file, base="configs/default.yaml", environ={})


def test_game_config_path() -> None:
    assert game_config_path("foo") == Path("configs/foo.yaml")


def test_build_executor_requires_game_section(tmp_path: Path) -> None:
    cfg = load_config("configs/default.yaml", environ={})  # game: null
    with pytest.raises(RunnerError, match="нет секции game"):
        build_executor(cfg)


def test_build_executor_requires_policy(tmp_path: Path) -> None:
    path = tmp_path / "nopolicy.yaml"
    path.write_text("game:\n  id: g\n  states: [menu]\n", encoding="utf-8")
    cfg = load_config(path, environ={})
    with pytest.raises(RunnerError, match="policy пуст"):
        build_executor(cfg)


def test_build_executor_missing_classifier_rules(tmp_path: Path) -> None:
    path = tmp_path / "norules.yaml"
    path.write_text(
        "game:\n  id: norules\n  states: [menu]\n  policy:\n    menu: {kind: finish}\n",
        encoding="utf-8",
    )
    cfg = load_config(path, environ={})
    with pytest.raises(RunnerError, match="нет ни обученной модели"):
        build_executor(cfg, adb=FakeAdb())


def test_run_offer_end_to_end_with_fakes(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    adb = FakeAdb()
    ocr = QueueOcr([[_token("Play")], [_token("Reward granted")]])
    store = MemoryStore()
    stdout = io.StringIO()

    code = run_offer(
        cfg,
        max_steps=10,
        step_timeout_s=60.0,
        adb=adb,
        ocr=ocr,
        store=store,
        sleep=lambda _s: None,
        stdout=stdout,
    )

    assert code == 0
    payload = json.loads(stdout.getvalue())
    assert payload["success"] is True
    assert payload["reason"] == "reward_detected"
    assert adb.connected is True
    assert any(call[:2] == ["input", "tap"] for call in adb.shell_calls)
    assert len(store.saved) == 1
    assert store.saved[0].success is True


def test_run_offer_failure_exit_code(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    stdout = io.StringIO()
    code = run_offer(
        cfg,
        max_steps=2,
        step_timeout_s=60.0,
        adb=FakeAdb(),
        ocr=QueueOcr([[_token("nothing")]]),  # ни награды, ни таймаута — упрётся в max_steps
        store=MemoryStore(),
        sleep=lambda _s: None,
        stdout=stdout,
    )
    assert code == 1
    payload = json.loads(stdout.getvalue())
    assert payload["success"] is False
    assert payload["reason"] == "max_steps"


def test_cli_missing_game_config(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["run-offer", "--game", "definitely-missing-game"])
    assert code == 2
    assert "не найден" in capsys.readouterr().err


def test_cli_requires_game_argument() -> None:
    with pytest.raises(SystemExit) as excinfo:
        main(["run-offer"])
    assert excinfo.value.code == 2


def test_cli_invalid_game_config(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # игра есть, но policy ссылается на неизвестное состояние → ConfigError → 2
    bad = Path("configs") / "cli-bad-game.yaml"
    bad.write_text(
        "game:\n  id: cli-bad\n  states: [menu]\n  policy:\n    nope: {kind: finish}\n",
        encoding="utf-8",
    )
    try:
        code = main(["run-offer", "--game", "cli-bad-game"])
        assert code == 2
        assert "отсутствуют в game.states" in capsys.readouterr().err
    finally:
        bad.unlink(missing_ok=True)
