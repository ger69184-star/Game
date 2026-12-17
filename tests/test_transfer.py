"""Канонические состояния, маппинг и универсальная политика (V2.2)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import cast

import pytest
import yaml

from gameagent.config import TransferConfig
from gameagent.control.interfaces import InputDriver, RewardDetector
from gameagent.control.reward import OcrRewardDetector
from gameagent.learning.interfaces import TrajectoryStore
from gameagent.models import (
    Action,
    ActionKind,
    CanonicalState,
    Frame,
    OcrToken,
    Trajectory,
)
from gameagent.perception.classifier import RuleStateClassifier
from gameagent.perception.interfaces import OcrEngine, ScreenCapturer
from gameagent.planner.fsm import FsmOfferExecutor
from gameagent.planner.transfer import (
    DEFAULT_MAPPING_DIR,
    MappingError,
    StateMapping,
    TransferPolicy,
)

_RAW = {
    "states": {
        "MAIN_MENU": "MENU",
        "BATTLE": "COMBAT",
        "REWARD_SCREEN": "REWARD",
        "interstitial": "AD",
    }
}


def _write_mapping(path: Path, payload: Mapping[str, object]) -> Path:
    path.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return path


# --- StateMapping -----------------------------------------------------------


def test_mapping_load_and_fallback(tmp_path: Path) -> None:
    mapping = StateMapping.load(_write_mapping(tmp_path / "m.yaml", _RAW))
    assert mapping.canonical("MAIN_MENU") == CanonicalState.MENU
    assert mapping.canonical("BATTLE") == CanonicalState.COMBAT
    assert mapping.canonical("interstitial") == CanonicalState.AD
    assert mapping.canonical("???") == CanonicalState.UNKNOWN
    assert len(mapping) == 4


def test_mapping_rejects_unknown_canonical(tmp_path: Path) -> None:
    path = _write_mapping(tmp_path / "bad.yaml", {"states": {"X": "PARTY"}})
    with pytest.raises(MappingError, match="PARTY"):
        StateMapping.load(path)


def test_mapping_requires_states_section(tmp_path: Path) -> None:
    path = _write_mapping(tmp_path / "bad.yaml", {"nope": 1})
    with pytest.raises(MappingError, match="states"):
        StateMapping.load(path)


def test_mapping_missing_file(tmp_path: Path) -> None:
    with pytest.raises(MappingError):
        StateMapping.load(tmp_path / "absent.yaml")


def test_default_path_sanitizes_game_id() -> None:
    path = StateMapping.default_path("my/game:v1")
    assert path.name == "my_game_v1.yaml"
    assert path.parent == DEFAULT_MAPPING_DIR


# --- TransferPolicy ---------------------------------------------------------


def _policy(**overrides: object) -> TransferPolicy:
    config = TransferConfig(
        enabled=True,
        reward_button_center=(540, 1700),
        ad_close_center=(1020, 120),
        **overrides,  # type: ignore[arg-type]
    )
    return TransferPolicy(config, StateMapping({"reward_screen": CanonicalState.REWARD}))


def test_reward_action_from_config_coords() -> None:
    action = _policy().action_for(CanonicalState.REWARD)
    assert action is not None
    assert action.kind == ActionKind.TAP_POINT
    assert action.point == (540, 1700)


def test_ad_action_from_config_coords() -> None:
    action = _policy().action_for(CanonicalState.AD)
    assert action is not None
    assert action.point == (1020, 120)


def test_other_states_delegate() -> None:
    policy = _policy()
    for canonical in (
        CanonicalState.MENU,
        CanonicalState.COMBAT,
        CanonicalState.SHOP,
        CanonicalState.LOADING,
        CanonicalState.UNKNOWN,
    ):
        assert policy.action_for(canonical) is None


def test_missing_coords_delegate() -> None:
    policy = TransferPolicy(
        TransferConfig(enabled=True, reward_button_center=None, ad_close_center=None),
        None,
    )
    assert policy.action_for(CanonicalState.REWARD) is None
    assert policy.action_for(CanonicalState.AD) is None


def test_disabled_policy_always_delegates() -> None:
    policy = TransferPolicy(
        TransferConfig(
            enabled=False,
            reward_button_center=(1, 1),
            ad_close_center=(2, 2),
        ),
        None,
    )
    assert policy.action_for(CanonicalState.REWARD) is None


def test_action_for_state_needs_mapping() -> None:
    assert _policy().action_for_state("reward_screen") is not None
    assert (
        TransferPolicy(
            TransferConfig(enabled=True, reward_button_center=(1, 1)), None
        ).action_for_state("reward_screen")
        is None
    )


# --- FSM: transfer имеет приоритет над игровой политикой ---------------------


class _Capturer:
    def capture(self) -> Frame:
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
        return Frame(png_bytes=png, width=1080, height=1920, timestamp=1.0)


class _QueueOcr:
    def __init__(self, batches: list[list[OcrToken]]) -> None:
        self._batches = batches
        self._index = 0

    def run(self, frame: Frame) -> list[OcrToken]:  # noqa: ARG002
        batch = self._batches[min(self._index, len(self._batches) - 1)]
        self._index += 1
        return batch


class _Driver:
    def __init__(self) -> None:
        self.taps: list[tuple[int, int]] = []

    def tap(self, x: int, y: int) -> None:
        self.taps.append((x, y))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:  # noqa: ARG002
        raise AssertionError("не ожидали swipe")

    def type_text(self, text: str) -> None:  # noqa: ARG002
        raise AssertionError("не ожидали type_text")

    def key(self, keycode: str) -> None:  # noqa: ARG002
        raise AssertionError("не ожидали key")


class _Store:
    def __init__(self) -> None:
        self.saved: list[Trajectory] = []

    def save(self, trajectory: Trajectory) -> None:
        self.saved.append(trajectory)

    def list(self, *, game_id: str | None = None, limit: int = 100) -> list[Trajectory]:  # noqa: ARG002
        return []


def _tokens(*texts: str) -> list[OcrToken]:
    return [OcrToken(text=text, confidence=0.9, bbox=(0, 0, 1, 1)) for text in texts]


def test_fsm_prefers_transfer_action_and_records_canonical() -> None:
    """REWARD-screen без игровой политики → тап transfer-координаты."""
    driver = _Driver()
    store = _Store()
    executor = FsmOfferExecutor(
        capturer=cast(ScreenCapturer, _Capturer()),
        ocr=cast(OcrEngine, _QueueOcr([_tokens("claim"), _tokens("claim")])),
        classifier=RuleStateClassifier({"reward_screen": ("claim",)}, default_state="menu"),
        driver=cast(InputDriver, driver),
        policy={"menu": Action(kind=ActionKind.TAP_POINT, point=(1, 2))},
        reward_detector=cast(RewardDetector, OcrRewardDetector(["reward granted"])),
        store=cast(TrajectoryStore, store),
        game_id="demo",
        transfer=_policy(),
        sleep=lambda _s: None,
        now=lambda: 1000.0,
    )
    executor.run("goal", max_steps=1, step_timeout_s=60.0)
    # Игровая политика не знает reward_screen — выжил только transfer-тап.
    assert driver.taps == [(540, 1700)]
    assert store.saved, "траектория должна сохраниться"
    step = store.saved[0].steps[0]
    assert step.state == "reward_screen"
    assert step.extra.get("canonical") == "REWARD"


def test_fsm_without_transfer_uses_game_policy() -> None:
    driver = _Driver()
    executor = FsmOfferExecutor(
        capturer=cast(ScreenCapturer, _Capturer()),
        ocr=cast(OcrEngine, _QueueOcr([_tokens("play"), _tokens("play")])),
        classifier=RuleStateClassifier({"menu": ("play",)}, default_state="unknown"),
        driver=cast(InputDriver, driver),
        policy={"menu": Action(kind=ActionKind.TAP_POINT, point=(7, 8))},
        reward_detector=cast(RewardDetector, OcrRewardDetector(["reward granted"])),
        sleep=lambda _s: None,
        now=lambda: 1000.0,
    )
    executor.run("goal", max_steps=1, step_timeout_s=60.0)
    assert driver.taps == [(7, 8)]
