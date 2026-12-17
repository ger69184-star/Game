"""Транспорт к устройству (V4): протокол Transport и три реализации.

Протокол по ТЗ: tap / swipe / screencap / launch_app. Дополнительно —
shell / type_text / key: без них InputDriver и агент не работают, поэтому
«агент без изменений» сохраняется (M2-код зовёт тот же AdbClient).

Выбор — секция transport: конфига (`transport.type`):

- local_adb   — subprocess adb к ПК-эмулятору (по умолчанию);
- network_adb — то же + принудительный `adb connect <address>` (телефон/эмулятор по сети);
- shizuku     — команды через Shizuku-раннер на устройстве (без ПК);
                реальный CLI/binder — TODO(unknown), см. ShizukuTransport.

Замер «ПК-эмулятор vs телефон-хост» — scripts/bench_transport.py;
данные — docs/transport-setup.md.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from gameagent.device import AdbClient, SubprocessAdbClient

if TYPE_CHECKING:
    from gameagent.config import AdbConfig, AppConfig, TransportConfig

_LAUNCH_ARGS = ("-c", "android.intent.category.LAUNCHER", "1")


class TransportError(RuntimeError):
    """Транспорт недоступен/настроен неверно (не роняет агента вне сборки)."""


@runtime_checkable
class Transport(Protocol):
    """Канал к устройству: базовые операции (ТЗ V4) + shell-расширение."""

    def tap(self, x: int, y: int) -> None: ...

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None: ...

    def screencap(self) -> bytes:
        """PNG-кадр экрана."""
        ...

    def launch_app(self, package: str) -> None:
        """Запустить приложение (LAUNCHER-интент)."""
        ...

    def type_text(self, text: str) -> None: ...

    def key(self, keycode: str) -> None: ...

    def shell(self, args: Sequence[str], *, timeout_s: float = 30.0) -> str: ...


class AdbTransport:
    """Реализация поверх AdbClient: input-команды и screencap через adb."""

    def __init__(self, client: AdbClient) -> None:
        self._client = client

    @property
    def client(self) -> AdbClient:
        """AdbClient для существующего агента (capture/input/recovery)."""
        return self._client

    def tap(self, x: int, y: int) -> None:
        self.shell(["input", "tap", str(int(x)), str(int(y))])

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        self.shell(
            [
                "input",
                "swipe",
                str(int(x1)),
                str(int(y1)),
                str(int(x2)),
                str(int(y2)),
                str(int(duration_ms)),
            ]
        )

    def screencap(self) -> bytes:
        return self._client.screencap()

    def launch_app(self, package: str) -> None:
        self.shell(["monkey", "-p", package, *_LAUNCH_ARGS])

    def type_text(self, text: str) -> None:
        from gameagent.control.input import escape_adb_text  # noqa: PLC0415

        self.shell(["input", "text", escape_adb_text(text)])

    def key(self, keycode: str) -> None:
        self.shell(["input", "keyevent", keycode])

    def shell(self, args: Sequence[str], *, timeout_s: float = 30.0) -> str:
        return self._client.shell(args, timeout_s=timeout_s)


class LocalADBTransport(AdbTransport):
    """ADB к локальному эмулятору: subprocess, connect только если задан."""

    @classmethod
    def from_config(cls, cfg: AdbConfig) -> LocalADBTransport:
        client = SubprocessAdbClient.from_config(cfg)
        client.connect()
        return cls(client)


class NetworkADBTransport(AdbTransport):
    """ADB по сети: принудительный connect к address (телефон-хост/эмулятор по TCP)."""

    @classmethod
    def from_config(cls, cfg: AdbConfig) -> NetworkADBTransport:
        if not cfg.address:
            raise TransportError(
                "transport.type=network_adb требует adb.address "
                "(например 192.168.1.10:5555) — TODO(unknown): адрес "
                "устройства, проверить `adb connect` на машине"
            )
        client = SubprocessAdbClient.from_config(cfg)
        client.connect()
        return cls(client)


class ShizukuTransport:
    """Команды через Shizuku на устройстве (без ПК и без root).

    Раннер инжектируется: `runner(argv)` выполняет shell-команду на
    устройстве и возвращает stdout (байты). Реальный способ запуска —
    TODO(unknown): Shizuku CLI/binder-интеграция; проверить на телефоне
    с установленным Shizuku (`adb shell sh /sdcard/Android/data/...` —
    уточнить по документации Shizuku v13+). Без раннера — TransportError.
    """

    def __init__(self, runner: Callable[[Sequence[str]], bytes]) -> None:
        self._runner = runner

    @classmethod
    def from_config(cls, cfg: TransportConfig) -> ShizukuTransport:
        if not cfg.shizuku_command:
            raise TransportError(
                "transport.type=shizuku требует transport.shizuku_command — "
                "TODO(unknown): реальная команда Shizuku (CLI/binder); "
                "способ проверки: установить Shizuku на устройстве и "
                "выполнить команду вручную"
            )
        command = tuple(cfg.shizuku_command)

        def runner(argv: Sequence[str]) -> bytes:
            import subprocess  # noqa: PLC0415

            try:
                proc = subprocess.run(
                    [*command, *argv],
                    capture_output=True,
                    timeout=30.0,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise TransportError(f"shizuku-команда не выполнена: {exc}") from exc
            if proc.returncode != 0:
                raise TransportError(
                    f"shizuku rc={proc.returncode}: {proc.stderr.decode(errors='replace')[:200]}"
                )
            return proc.stdout

        return cls(runner)

    def tap(self, x: int, y: int) -> None:
        self.shell(["input", "tap", str(int(x)), str(int(y))])

    def swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int) -> None:
        self.shell(
            [
                "input",
                "swipe",
                str(int(x1)),
                str(int(y1)),
                str(int(x2)),
                str(int(y2)),
                str(int(duration_ms)),
            ]
        )

    def screencap(self) -> bytes:
        # exec-out даёт сырые PNG без CRLF-искажений.
        return self._runner(["exec-out", "screencap", "-p"])

    def launch_app(self, package: str) -> None:
        self.shell(["monkey", "-p", package, *_LAUNCH_ARGS])

    def type_text(self, text: str) -> None:
        from gameagent.control.input import escape_adb_text  # noqa: PLC0415

        self.shell(["input", "text", escape_adb_text(text)])

    def key(self, keycode: str) -> None:
        self.shell(["input", "keyevent", keycode])

    def shell(self, args: Sequence[str], *, timeout_s: float = 30.0) -> str:
        del timeout_s  # TODO(unknown): таймаут внутри shizuku-раннера
        return self._runner(args).decode("utf-8", errors="replace")


def build_transport(cfg: AppConfig) -> AdbTransport | ShizukuTransport:
    """Собрать транспорт по cfg.transport.type (единая DI-точка V4)."""
    transport_cfg = cfg.transport
    if transport_cfg.type == "local_adb":
        return LocalADBTransport.from_config(cfg.adb)
    if transport_cfg.type == "network_adb":
        return NetworkADBTransport.from_config(cfg.adb)
    if transport_cfg.type == "shizuku":
        return ShizukuTransport.from_config(transport_cfg)
    raise TransportError(f"неизвестный transport.type: {transport_cfg.type!r}")


def build_adb_client(cfg: AppConfig) -> AdbClient:
    """AdbClient для существующего агента: local/network — готов, shizuku — ошибка.

    Агент (capture/input/recovery) не меняется — меняется только источник
    клиента. Для shizuku клиента TODO(unknown): адаптер AdbClient поверх
    ShizukuTransport (проверить screencap/shell на устройстве).
    """
    transport = build_transport(cfg)
    if isinstance(transport, AdbTransport):
        return transport.client
    raise TransportError(
        "transport.type=shizuku ещё не подключён к агенту: нужен AdbClient-"
        "адаптер поверх ShizukuTransport — TODO(unknown): реализовать после "
        "проверки реального Shizuku-раннера на устройстве"
    )
