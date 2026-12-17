"""Скелет-тесты интерфейсов: все Protocol четырёх модулей экспортируются
и удовлетворяются типизированными фейками (без эмулятора, чистые данные).
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from gameagent import control, learning, perception, planner
from gameagent.device import AdbClient
from gameagent.models import (
    Action,
    ActionKind,
    Frame,
    OcrToken,
    OfferResult,
    ScreenState,
    StepRecord,
    Trajectory,
    UiElement,
)


def _frame() -> Frame:
    return Frame(png_bytes=b"\x89PNG\r\n", width=10, height=10, timestamp=1.0)


class FakeCapturer:
    def capture(self) -> Frame:
        return _frame()


class FakeOcr:
    def run(self, frame: Frame) -> Sequence[OcrToken]:
        return (OcrToken(text="Play", confidence=0.9, bbox=(0, 0, 10, 10)),)


class FakeDetector:
    def detect(self, frame: Frame) -> Sequence[UiElement]:
        return (UiElement(name="play_btn", bbox=(0, 0, 10, 10), score=0.95),)


class FakeClassifier:
    def classify(self, frame: Frame, tokens: Sequence[OcrToken]) -> ScreenState:
        return ScreenState(name="menu", confidence=0.9, tokens=tuple(tokens))


class FakeInput:
    def tap(self, x: int, y: int) -> None:
        return None

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        return None

    def type_text(self, text: str) -> None:
        return None

    def key(self, keycode: str) -> None:
        return None


class FakeJitter:
    def offset_xy(self, x: int, y: int) -> tuple[int, int]:
        return x, y

    def delay_s(self, base_s: float) -> float:
        return base_s


class FakeRewardDetector:
    def check(self, texts: tuple[str, ...]) -> object | None:
        return None


class FakePlanner:
    def decide(self, state: ScreenState, goal: str) -> planner.PlannerDecision:
        return planner.PlannerDecision(
            action=Action(kind=ActionKind.TAP_ELEMENT, target="play"),
            rationale="fake",
        )


class FakeGuideRetriever:
    def search(self, query: str, *, k: int = 5) -> Sequence[planner.GuideChunk]:
        return ()


class FakeExecutor:
    def run(self, goal: str, *, max_steps: int, step_timeout_s: float) -> OfferResult:
        return OfferResult(success=False, steps=0, final_state="", reason="fake")


class FakeTrajectoryStore:
    def save(self, trajectory: Trajectory) -> None:
        return None

    def list(self, *, game_id: str | None = None, limit: int = 100) -> Sequence[Trajectory]:
        return ()


class FakeExperienceIndex:
    def similar_steps(self, game_id: str, state: str, *, k: int = 5) -> Sequence[StepRecord]:
        return ()


class FakeSelfCritic:
    def critique(self, trajectory: Trajectory) -> learning.CritiqueReport:
        return learning.CritiqueReport(summary="ok")


class FakeAdbClient:
    def connect(self) -> None:
        return None

    def is_connected(self) -> bool:
        return True

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        return ""

    def screencap(self) -> bytes:
        return b""


def test_perception_protocols_accept_fakes() -> None:
    assert isinstance(FakeCapturer(), perception.ScreenCapturer)
    assert isinstance(FakeOcr(), perception.OcrEngine)
    assert isinstance(FakeDetector(), perception.ElementDetector)
    assert isinstance(FakeClassifier(), perception.StateClassifier)


def test_control_protocols_accept_fakes() -> None:
    assert isinstance(FakeInput(), control.InputDriver)
    assert isinstance(FakeJitter(), control.Jitter)
    assert isinstance(FakeRewardDetector(), control.RewardDetector)


def test_planner_protocols_accept_fakes() -> None:
    assert isinstance(FakePlanner(), planner.Planner)
    assert isinstance(FakeGuideRetriever(), planner.GuideRetriever)
    assert isinstance(FakeExecutor(), planner.OfferExecutor)


def test_learning_protocols_accept_fakes() -> None:
    assert isinstance(FakeTrajectoryStore(), learning.TrajectoryStore)
    assert isinstance(FakeExperienceIndex(), learning.ExperienceIndex)
    assert isinstance(FakeSelfCritic(), learning.SelfCritic)


def test_device_protocol_accepts_fake() -> None:
    assert isinstance(FakeAdbClient(), AdbClient)


def test_planner_decision_requires_exactly_one_target() -> None:
    decision = planner.PlannerDecision(subgoal="open shop")
    assert decision.action is None
    assert decision.subgoal == "open shop"

    with pytest.raises(ValueError):
        planner.PlannerDecision()  # ни action, ни subgoal
    with pytest.raises(ValueError):
        planner.PlannerDecision(
            action=Action(kind=ActionKind.WAIT),
            subgoal="both",
        )


def test_action_kinds_are_stable_strings() -> None:
    assert str(ActionKind.TAP_ELEMENT) == "tap_element"
    assert ActionKind.FINISH.value == "finish"


def test_ui_element_center() -> None:
    el = UiElement(name="btn", bbox=(0, 0, 10, 20), score=1.0)
    assert el.center == (5, 10)
