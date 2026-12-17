"""Транспорт V4: протокол, ADB-реализации, shizuku, выбор по конфигу."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from gameagent.config import AdbConfig, AppConfig, TransportConfig, load_config
from gameagent.control.transport import (
    AdbTransport,
    LocalADBTransport,
    NetworkADBTransport,
    ShizukuTransport,
    Transport,
    TransportError,
    build_adb_client,
    build_transport,
)


class FakeAdb:
    def __init__(self, *, address: str | None = None, connected: bool = True) -> None:
        self.commands: list[tuple[str, ...]] = []
        self.connects = 0
        self._address = address
        self._connected = connected

    def connect(self) -> None:
        self.connects += 1

    def is_connected(self) -> bool:
        return self._connected

    def shell(self, args: Sequence[str], *, timeout_s: float = 30.0) -> str:
        del timeout_s
        self.commands.append(tuple(args))
        return ""

    def screencap(self) -> bytes:
        self.commands.append(("screencap",))
        return b"\x89PNG\r\n\x1a\nfake"


def test_adb_transport_protocol_methods() -> None:
    adb = FakeAdb()
    transport: Transport = AdbTransport(adb)
    transport.tap(10, 20)
    transport.swipe(1, 2, 3, 4, 250)
    assert transport.screencap().startswith(b"\x89PNG")
    transport.launch_app("com.example.game")
    transport.type_text("hi there")
    transport.key("KEYCODE_BACK")
    assert ("input", "tap", "10", "20") in adb.commands
    assert ("input", "swipe", "1", "2", "3", "4", "250") in adb.commands
    launch = ("monkey", "-p", "com.example.game", "-c", "android.intent.category.LAUNCHER", "1")
    assert launch in adb.commands
    assert ("input", "text", "hi%sthere") in adb.commands
    assert ("input", "keyevent", "KEYCODE_BACK") in adb.commands


def test_adb_transport_is_runtime_protocol() -> None:
    assert isinstance(AdbTransport(FakeAdb()), Transport)
    assert not isinstance(object(), Transport)


def test_network_adb_requires_address() -> None:
    with pytest.raises(TransportError, match="adb.address"):
        NetworkADBTransport.from_config(AdbConfig(address=None))


def test_network_adb_connects_to_address(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[FakeAdb] = []

    def fake_from_config(cfg: AdbConfig) -> FakeAdb:
        client = FakeAdb(address=cfg.address)
        created.append(client)
        return client

    monkeypatch.setattr(
        "gameagent.control.transport.SubprocessAdbClient.from_config", fake_from_config
    )
    transport = NetworkADBTransport.from_config(AdbConfig(address="192.168.1.7:5555"))
    assert created and created[0].connects == 1
    transport.tap(5, 5)
    assert created[0].commands[-1] == ("input", "tap", "5", "5")


def test_local_adb_builds_and_connects(monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[FakeAdb] = []

    def fake_from_config(cfg: AdbConfig) -> FakeAdb:
        client = FakeAdb()
        created.append(client)
        return client

    monkeypatch.setattr(
        "gameagent.control.transport.SubprocessAdbClient.from_config", fake_from_config
    )
    transport = LocalADBTransport.from_config(AdbConfig())
    assert created and created[0].connects == 1
    assert isinstance(transport, AdbTransport)


def test_shizuku_without_command_is_todo() -> None:
    with pytest.raises(TransportError, match="TODO\\(unknown\\)"):
        ShizukuTransport.from_config(TransportConfig(type="shizuku"))


def test_shizuku_uses_injected_runner() -> None:
    seen: list[tuple[str, ...]] = []

    def runner(argv: Sequence[str]) -> bytes:
        seen.append(tuple(argv))
        return b"\x89PNG\r\n\x1a\n"

    transport = ShizukuTransport(runner)
    transport.tap(7, 8)
    transport.launch_app("com.x")
    assert transport.screencap().startswith(b"\x89PNG")
    assert ("input", "tap", "7", "8") in seen
    assert any(item[0] == "monkey" for item in seen)
    assert any(item[:2] == ("exec-out", "screencap") for item in seen)


def test_shizuku_runner_failure_raises() -> None:
    def runner(argv: Sequence[str]) -> bytes:
        del argv
        raise TransportError("device offline")

    transport = ShizukuTransport(runner)
    with pytest.raises(TransportError, match="device offline"):
        transport.tap(1, 1)


def test_build_transport_by_config_type(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_from_config(cfg: AdbConfig) -> FakeAdb:
        return FakeAdb()

    monkeypatch.setattr(
        "gameagent.control.transport.SubprocessAdbClient.from_config", fake_from_config
    )
    cfg = AppConfig()
    assert isinstance(build_transport(cfg), LocalADBTransport)
    net = AppConfig(transport=TransportConfig(type="network_adb"))
    # без адреса — ошибка; с адресом — NetworkADBTransport
    with pytest.raises(TransportError, match="adb.address"):
        build_transport(net)
    net_ok = AppConfig(
        transport=TransportConfig(type="network_adb"),
        adb=AdbConfig(address="10.0.0.2:5555"),
    )
    assert isinstance(build_transport(net_ok), NetworkADBTransport)
    shz = AppConfig(transport=TransportConfig(type="shizuku"))
    with pytest.raises(TransportError, match="TODO\\(unknown\\)"):
        build_transport(shz)


def test_build_adb_client_agent_path(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_from_config(cfg: AdbConfig) -> FakeAdb:
        return FakeAdb()

    monkeypatch.setattr(
        "gameagent.control.transport.SubprocessAdbClient.from_config", fake_from_config
    )
    client = build_adb_client(AppConfig())
    assert isinstance(client, FakeAdb)
    with pytest.raises(TransportError, match="shizuku"):
        build_adb_client(AppConfig(transport=TransportConfig(type="shizuku")))


def test_default_yaml_selects_local_adb() -> None:
    cfg = load_config(base=Path("configs/default.yaml"), environ={})
    assert cfg.transport.type == "local_adb"
    assert cfg.transport.shizuku_command is None
