"""Идентификация сборки кода для полей build_hash/policy_version (V2.1)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

_ENV_VAR = "GAMEAGENT_BUILD_HASH"
_GIT_TIMEOUT_S = 5.0


def get_build_hash(cwd: Path | None = None) -> str:
    """Короткий hash коммита сборки.

    Порядок: env GAMEAGENT_BUILD_HASH → `git rev-parse --short=12 HEAD`
    → "unknown". Поле попадает в каждую траекторию, чтобы сравнивать
    эксперименты между собой.
    """
    env_value = os.environ.get(_ENV_VAR)
    if env_value:
        return env_value
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short=12", "HEAD"],
            capture_output=True,
            timeout=_GIT_TIMEOUT_S,
            check=False,
            cwd=cwd,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if proc.returncode != 0:
        return "unknown"
    return proc.stdout.decode().strip() or "unknown"
