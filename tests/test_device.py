"""Юнит-тесты SubprocessAdbClient: подменённый runner, без реального adb."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from gameagent.config import AdbConfig
from gameagent.device import AdbError, SubprocessAdbClient

_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
_DEVICES_OK = b"List of devices attached\nemulator-5554\tdevice\n"
_DEVICES_TCP = b"List of devices attached\n127.0.0.1:5555\tdevice\n"
_DEVICES_EMPTY = b"List of devices attached\n\n"

RunnerCall = tuple[list[str], float]


def scripted_runner(
    responses: dict[str, tuple[int, bytes, bytes]],
    calls: list[RunnerCall] | None = None,
) -> Callable[[list[str], float], tuple[int, bytes, bytes]]:
    def runner(argv: list[str], timeout_s: float) -> tuple[int, bytes, bytes]:
        if calls is not None:
            calls.append((list(argv), timeout_s))
        key = argv[1] if len(argv) > 1 else argv[0]
        if key not in responses:
            return (1, b"", f"unexpected: {argv}".encode())
        return responses[key]

    return runner


def test_devices_parses_connected_serial() -> None:
    client = SubprocessAdbClient(
        serial="emulator-5554",
        runner=scripted_runner({"devices": (0, _DEVICES_OK, b"")}),
    )
    assert client.is_connected() is True


def test_devices_false_when_other_device_only() -> None:
    client = SubprocessAdbClient(
        serial="emulator-5554",
        runner=scripted_runner({"devices": (0, _DEVICES_TCP, b"")}),
    )
    assert client.is_connected() is False


def test_is_connected_address_match() -> None:
    client = SubprocessAdbClient(
        address="127.0.0.1:5555",
        runner=scripted_runner({"devices": (0, _DEVICES_TCP, b"")}),
    )
    assert client.is_connected() is True


def test_is_connected_offline_state_not_counted() -> None:
    offline = b"List of devices attached\nemulator-5554\toffline\n"
    client = SubprocessAdbClient(runner=scripted_runner({"devices": (0, offline, b"")}))
    assert client.is_connected() is False


def test_connect_success_after_retry() -> None:
    state = {"n": 0}
    slept: list[float] = []

    def runner(argv: list[str], timeout_s: float) -> tuple[int, bytes, bytes]:
        if argv[1] == "connect":
            return (0, b"connected to 127.0.0.1:5555", b"")
        state["n"] += 1
        if state["n"] < 2:
            return (0, _DEVICES_EMPTY, b"")
        return (0, _DEVICES_TCP, b"")

    client = SubprocessAdbClient(
        address="127.0.0.1:5555",
        runner=runner,
        sleep=slept.append,
        connect_timeout_s=5.0,
    )
    client.connect()  # не бросает
    assert state["n"] >= 2
    assert slept, "между попытками должна быть пауза"


def test_connect_timeout_raises() -> None:
    client = SubprocessAdbClient(
        address="127.0.0.1:5555",
        runner=scripted_runner({"connect": (0, b"", b""), "devices": (0, _DEVICES_EMPTY, b"")}),
        sleep=lambda _s: None,
        connect_timeout_s=0.0,  # дедлайн уже прошёл после первой попытки
    )
    with pytest.raises(AdbError, match="Не удалось подключиться"):
        client.connect()


def test_connect_without_address_is_noop() -> None:
    calls: list[RunnerCall] = []
    client = SubprocessAdbClient(runner=scripted_runner({}, calls))
    client.connect()
    assert calls == []


def test_shell_returns_stdout() -> None:
    client = SubprocessAdbClient(
        runner=scripted_runner({"shell": (0, b"42\n", b"")}),
    )
    assert client.shell(["getprop", "ro.build.version.release"], timeout_s=5.0) == "42\n"


def test_shell_nonzero_raises() -> None:
    client = SubprocessAdbClient(runner=scripted_runner({"shell": (1, b"", b"boom")}))
    with pytest.raises(AdbError, match="boom"):
        client.shell(["am", "start", "-n", "x/y"], timeout_s=5.0)


def test_screencap_returns_png() -> None:
    client = SubprocessAdbClient(runner=scripted_runner({"exec-out": (0, _PNG, b"")}))
    assert client.screencap() == _PNG


def test_screencap_rejects_non_png() -> None:
    client = SubprocessAdbClient(runner=scripted_runner({"exec-out": (0, b"garbage", b"")}))
    with pytest.raises(AdbError, match="не PNG"):
        client.screencap()


def test_screencap_nonzero_raises() -> None:
    client = SubprocessAdbClient(runner=scripted_runner({"exec-out": (1, b"", b"err")}))
    with pytest.raises(AdbError, match="err"):
        client.screencap()


def test_from_config_maps_fields() -> None:
    cfg = AdbConfig(
        executable="/opt/platform-tools/adb",
        serial="emulator-5554",
        address="127.0.0.1:5555",
        connect_timeout_s=3.0,
        command_timeout_s=7.0,
    )
    client = SubprocessAdbClient.from_config(cfg)
    calls: list[RunnerCall] = []
    client._runner = scripted_runner({}, calls)
    assert client._executable == "/opt/platform-tools/adb"
    assert client._serial == "emulator-5554"
    assert client._address == "127.0.0.1:5555"
    assert client._connect_timeout_s == 3.0
    assert client._command_timeout_s == 7.0


def test_missing_adb_binary_raises_adb_error() -> None:
    client = SubprocessAdbClient(executable="/nonexistent/adb-binary")
    with pytest.raises(AdbError, match="не найден"):
        client.is_connected()
