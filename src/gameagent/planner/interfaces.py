"""planner — верхнеуровневое планирование (RAG + LLM) и исполнитель.

M2: детерминированный FSM-исполнитель поверх состояний из M1.
M3: RAG-планировщик вызывается, когда FSM не знает, что делать.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from gameagent.models import Action, OfferResult, ScreenState

__all__ = [
    "GuideChunk",
    "GuideRetriever",
    "OfferExecutor",
    "Planner",
    "PlannerDecision",
]


@dataclass(frozen=True, slots=True)
class PlannerDecision:
    """Ответ планировщика: действие ИЛИ подцель для FSM, никогда и то и другое."""

    action: Action | None = None
    subgoal: str | None = None
    rationale: str = ""

    def __post_init__(self) -> None:
        if (self.action is None) == (self.subgoal is None):
            raise ValueError("PlannerDecision: ровно одно из action/subgoal должно быть задано")


@dataclass(frozen=True, slots=True)
class GuideChunk:
    """Фрагмент гайда, найденный RAG-поиском (M3)."""

    text: str
    source: str
    score: float


@runtime_checkable
class Planner(Protocol):
    """LLM/RAG-планировщик (M3): состояние + цель → следующий шаг."""

    def decide(self, state: ScreenState, goal: str) -> PlannerDecision: ...


@runtime_checkable
class GuideRetriever(Protocol):
    """Поиск по базе гайдов (M3: ChromaDB / sqlite-vec)."""

    def search(self, query: str, *, k: int = 5) -> Sequence[GuideChunk]: ...


@runtime_checkable
class OfferExecutor(Protocol):
    """Верхний цикл прохождения одного оффера (реализация FSM — M2).

    Таймаут шага и max_steps обязательны: длинных блокирующих циклов
    без таймаута в проекте быть не должно.
    """

    def run(self, goal: str, *, max_steps: int, step_timeout_s: float) -> OfferResult: ...
