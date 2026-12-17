"""Recovery после падений: переподключение и (опционально) перезапуск эмулятора."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable, Sequence

from gameagent.device import AdbClient, AdbError

# (argv, timeout) -> returncode; подменяется в тестах.
CommandRunner = Callable[[Sequence[str], float], int]


def _run_command(argv: Sequence[str], timeout_s: float) -> int:
    try:
        proc = subprocess.run(list(argv), timeout=timeout_s, check=False)
    except (subprocess.TimeoutExpired, OSError):
        return 1
    return proc.returncode


class DeviceRecovery:
    """Попытки вернуть устройство в рабочее состояние после AdbError.

    Порядок: adb connect → (если задан restart_command) перезапуск эмулятора
    → ожидание is_connected до ready_timeout_s. Всё ограничено таймаутами.
    """

    def __init__(
        self,
        adb: AdbClient,
        *,
        restart_command: Sequence[str] | None = None,
        restart_timeout_s: float = 60.0,
        ready_timeout_s: float = 60.0,
        max_attempts: int = 2,
        command_runner: CommandRunner = _run_command,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._adb = adb
        self._restart_command = tuple(restart_command) if restart_command else None
        self._restart_timeout = restart_timeout_s
        self._ready_timeout = ready_timeout_s
        self._max_attempts = max_attempts
        self._command_runner = command_runner
        self._sleep = sleep
        self._monotonic = monotonic

    def recover(self, reason: str) -> bool:
        """Вернуть True, если устройство снова доступно; False — сдались.

        Ошибки здесь не поднимаются: recovery никогда не роняет агента.
        """
        del reason  # причина — для логов вызывающей стороны
        for _attempt in range(self._max_attempts):
            try:
                self._adb.connect()
                if self._adb.is_connected():
                    return True
            except AdbError:
                pass
            if self._restart_command is not None:
                self._command_runner(self._restart_command, self._restart_timeout)
            deadline = self._monotonic() + self._ready_timeout
            while self._monotonic() < deadline:
                try:
                    if self._adb.is_connected():
                        return True
                except AdbError:
                    pass
                self._sleep(1.0)
        return False
