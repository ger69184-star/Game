"""Низкоуровневый интерфейс ADB — общая инфраструктурная прослойка.

Реализация (subprocess поверх `adb`) приходит в M1; perception и control
зависят только от этого Protocol и не знают деталей запуска процессов.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from gameagent.config import AdbConfig

# (argv, timeout_s) -> (returncode, stdout, stderr); подменяется в тестах.
Runner = Callable[[list[str], float], tuple[int, bytes, bytes]]


class AdbError(RuntimeError):
    """Ошибка взаимодействия с ADB (нет устройства, таймаут, ненулевой код)."""


@runtime_checkable
class AdbClient(Protocol):
    """Минимальный контракт работы с одним подключённым устройством."""

    def connect(self) -> None:
        """Установить соединение (адрес — из конфига); идемпотентно, без вечных циклов."""
        ...

    def is_connected(self) -> bool:
        """Устройство доступно и отвечает на `adb devices`."""
        ...

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        """Выполнить `adb shell <args...>` и вернуть stdout; таймаут обязателен."""
        ...

    def screencap(self) -> bytes:
        """Вернуть PNG-байты текущего экрана (`adb exec-out screencap -p`)."""
        ...


class SubprocessAdbClient:
    """Реализация AdbClient поверх subprocess к бинарнику `adb`.

    Все вызовы ограничены таймаутами (connect_timeout_s / command_timeout_s);
    ошибки поднимаются как AdbError и обрабатываются вызывающей стороной.
    """

    def __init__(
        self,
        *,
        executable: str = "adb",
        serial: str | None = None,
        address: str | None = None,
        connect_timeout_s: float = 10.0,
        command_timeout_s: float = 30.0,
        runner: Runner | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._executable = executable
        self._serial = serial
        self._address = address
        self._connect_timeout_s = connect_timeout_s
        self._command_timeout_s = command_timeout_s
        self._runner = runner if runner is not None else self._run_subprocess
        self._sleep = sleep

    @classmethod
    def from_config(cls, cfg: AdbConfig) -> SubprocessAdbClient:
        return cls(
            executable=cfg.executable,
            serial=cfg.serial,
            address=cfg.address,
            connect_timeout_s=cfg.connect_timeout_s,
            command_timeout_s=cfg.command_timeout_s,
        )

    @staticmethod
    def _run_subprocess(argv: list[str], timeout_s: float) -> tuple[int, bytes, bytes]:
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AdbError(f"Таймаут {timeout_s}s: {' '.join(argv)}") from exc
        except FileNotFoundError as exc:
            raise AdbError(f"ADB не найден: {argv[0]} (проверь adb.executable)") from exc
        return proc.returncode, proc.stdout, proc.stderr

    def _adb_argv(self, *args: str) -> list[str]:
        argv = [self._executable]
        if self._serial:
            argv += ["-s", self._serial]
        argv += list(args)
        return argv

    def connect(self) -> None:
        """Подключиться к self._address (если задан); идемпотентно.

        Повторы ограничены connect_timeout_s — вечного цикла нет.
        """
        if not self._address:
            return
        deadline = time.monotonic() + self._connect_timeout_s
        while True:
            self._runner([self._executable, "connect", self._address], self._command_timeout_s)
            if self.is_connected():
                return
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AdbError(
                    f"Не удалось подключиться к {self._address} за {self._connect_timeout_s}s"
                )
            self._sleep(min(0.5, remaining))

    def is_connected(self) -> bool:
        rc, out, _ = self._runner([self._executable, "devices"], self._command_timeout_s)
        if rc != 0:
            return False
        lines = out.decode(errors="replace").splitlines()[1:]
        online = {
            line.split("\t", 1)[0]
            for line in lines
            if "\t" in line and line.rstrip().endswith("device")
        }
        if self._serial:
            return self._serial in online
        if self._address:
            return self._address in online
        return bool(online)

    def shell(self, args: Sequence[str], *, timeout_s: float) -> str:
        rc, out, err = self._runner(self._adb_argv("shell", *args), timeout_s)
        if rc != 0:
            raise AdbError(
                f"adb shell {' '.join(args)} -> код {rc}: {err.decode(errors='replace').strip()}"
            )
        return out.decode(errors="replace")

    def screencap(self) -> bytes:
        rc, out, err = self._runner(
            self._adb_argv("exec-out", "screencap", "-p"),
            self._command_timeout_s,
        )
        if rc != 0:
            raise AdbError(f"screencap -> код {rc}: {err.decode(errors='replace').strip()}")
        if not out.startswith(b"\x89PNG"):
            raise AdbError("screencap вернул не PNG (проверь устройство/драйверы)")
        return out
