"""Детектор награды по OCR-тексту (M2): «Reward granted» и аналоги."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence

from gameagent.models import RewardEvent


class OcrRewardDetector:
    """RewardDetector: ищет ключевые фразы награды в текстах кадра.

    Награда на самом деле может прийти с задержкой (TapJoy не мгновенно) —
    вызывающая сторона должна проверять статус повторно, см. docs.
    """

    def __init__(
        self,
        keywords: Sequence[str],
        *,
        now: Callable[[], float] = time.time,
    ) -> None:
        if not keywords:
            raise ValueError("reward_keywords не может быть пустым")
        self._keywords = tuple(word.casefold() for word in keywords)
        self._now = now

    def check(self, texts: tuple[str, ...]) -> RewardEvent | None:
        for text in texts:
            folded = text.casefold()
            if any(keyword in folded for keyword in self._keywords):
                return RewardEvent(text=text, timestamp=self._now())
        return None
