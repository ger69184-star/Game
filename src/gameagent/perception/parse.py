"""Парсинг OCR-токенов: числа, кнопки, статусы (M1)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from gameagent.models import OcrToken

# "1,234" / "12.5" / "12.5K" / "3M" — с разделителями тысяч или десятичной запятой.
_NUMBER_RE = re.compile(
    r"(?<![\w.])(\d{1,3}(?:[ ,]\d{3})+|\d+(?:[.,]\d+)?)(\s?[KMB])?(?![\w])",
    re.IGNORECASE,
)
_THOUSANDS_RE = re.compile(r"^\d{1,3}(?:[ ,]\d{3})+$")
_SUFFIX_MULTIPLIERS = {"K": 1e3, "M": 1e6, "B": 1e9}


@dataclass(frozen=True, slots=True)
class NumberHit:
    """Число, найденное в тексте кадра (с суффиксом K/M/B)."""

    text: str
    value: float
    bbox: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class ParsedScreen:
    """Структурированный вывод OCR-кадра для планировщика/логов."""

    numbers: tuple[NumberHit, ...]
    buttons: tuple[OcrToken, ...]
    statuses: tuple[OcrToken, ...]
    tokens: tuple[OcrToken, ...]


def extract_number(text: str) -> float | None:
    """Достать первое число из строки: 'Gold 1,234' → 1234.0, 'x12.5K' → 12500.0."""
    match = _NUMBER_RE.search(text)
    if not match:
        return None
    raw = match.group(1)
    suffix = (match.group(2) or "").strip().upper()
    if _THOUSANDS_RE.fullmatch(raw):
        raw = re.sub(r"[ ,]", "", raw)
    elif "," in raw and "." not in raw:
        # Европейская десятичная запятая ("12,5"), не разделитель тысяч.
        raw = raw.replace(",", ".")
    try:
        value = float(raw)
    except ValueError:
        return None
    return value * _SUFFIX_MULTIPLIERS.get(suffix, 1.0)


def parse_screen(
    tokens: Sequence[OcrToken],
    *,
    button_keywords: Sequence[str],
    status_keywords: Sequence[str],
) -> ParsedScreen:
    """Разбить токены на числа/кнопки/статусы по ключевым словам из конфига."""
    numbers = tuple(
        NumberHit(text=token.text, value=value, bbox=token.bbox)
        for token in tokens
        if (value := extract_number(token.text)) is not None
    )
    lowered = [(token, token.text.casefold()) for token in tokens]
    buttons = tuple(
        token
        for token, text in lowered
        if any(keyword.casefold() in text for keyword in button_keywords)
    )
    statuses = tuple(
        token
        for token, text in lowered
        if any(keyword.casefold() in text for keyword in status_keywords)
    )
    return ParsedScreen(numbers=numbers, buttons=buttons, statuses=statuses, tokens=tuple(tokens))
