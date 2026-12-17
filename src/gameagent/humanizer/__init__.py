"""Humanizer (V3): прокси над control с человекоподобным поведением."""

from gameagent.humanizer.config import HumanizerConfig, load_humanizer_config
from gameagent.humanizer.metrics import DodReport, compare
from gameagent.humanizer.proxy import HumanizerProxy

__all__ = [
    "DodReport",
    "HumanizerConfig",
    "HumanizerProxy",
    "compare",
    "load_humanizer_config",
]
