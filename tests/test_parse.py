"""Юнит-тесты парсинга OCR-текста: числа, кнопки, статусы."""

from __future__ import annotations

import pytest

from gameagent.models import OcrToken
from gameagent.perception.parse import extract_number, parse_screen


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Gold 1,234", 1234.0),
        ("12.5K", 12500.0),
        ("Level 12", 12.0),
        ("3M", 3_000_000.0),
        ("12,5", 12.5),
        ("99", 99.0),
        ("Reward 2B", 2_000_000_000.0),
        ("no numbers here", None),
        ("x2", None),  # множитель кнопки — не число
        ("x3M", None),
        ("", None),
    ],
)
def test_extract_number(text: str, expected: float | None) -> None:
    assert extract_number(text) == expected


def _token(text: str, confidence: float = 0.9) -> OcrToken:
    return OcrToken(text=text, confidence=confidence, bbox=(0, 0, 10, 10))


def test_parse_screen_splits_numbers_buttons_statuses() -> None:
    tokens = [
        _token("Play"),
        _token("Gold 1,234"),
        _token("Reward granted"),
        _token("Level 12"),
        _token("Some neutral text"),
    ]
    parsed = parse_screen(
        tokens,
        button_keywords=["play"],
        status_keywords=["reward granted"],
    )
    assert [hit.value for hit in parsed.numbers] == [1234.0, 12.0]
    assert [t.text for t in parsed.buttons] == ["Play"]
    assert [t.text for t in parsed.statuses] == ["Reward granted"]
    assert len(parsed.tokens) == len(tokens)


def test_parse_screen_is_case_insensitive() -> None:
    parsed = parse_screen(
        [_token("CLAIM REWARD")],
        button_keywords=["claim"],
        status_keywords=["reward"],
    )
    assert len(parsed.buttons) == 1
    assert len(parsed.statuses) == 1


def test_parse_screen_empty_input() -> None:
    parsed = parse_screen([], button_keywords=["play"], status_keywords=["done"])
    assert parsed.numbers == ()
    assert parsed.buttons == ()
    assert parsed.statuses == ()
