"""HTTP-сервер агента (V5): эндпоинты, авторизация, статусы, остановка."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from gameagent.server import AgentServer, RunRequest


class _Fixture:
    """Сервер на ephemeral-порту с подменным run_fn."""

    def __init__(
        self,
        tmp_path: Path,
        *,
        token: str | None = None,
        run_fn: Callable[[RunRequest, Callable[[], bool]], dict[str, Any]] | None = None,
    ) -> None:
        self.log_path = tmp_path / "gameagent.log"
        self.log_path.write_text('{"event":"boot"}\n', encoding="utf-8")
        self.server = AgentServer(
            host="127.0.0.1",
            port=0,
            token=token,
            run_fn=run_fn,
            log_path=self.log_path,
            build_hash_fn=lambda: "testbuild",
        )
        self.server.start_background()

    @property
    def base_url(self) -> str:
        return self.server.url

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        token: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            method=method,  # noqa: S310 — локальный тест
        )
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=5) as response:  # noqa: S310
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def close(self) -> None:
        self.server.shutdown()


@pytest.fixture()
def fixture(tmp_path: Path) -> Iterator[_Fixture]:
    def _run(request: RunRequest, should_stop: Callable[[], bool]) -> dict[str, Any]:
        del should_stop
        return {"success": True, "steps": 3, "game": request.game}

    fx = _Fixture(tmp_path, run_fn=_run)
    yield fx
    fx.close()


def test_health_and_status(fixture: _Fixture) -> None:
    code, body = fixture.request("GET", "/health")
    assert code == 200
    assert body == {"status": "ok", "build": "testbuild"}
    code, status = fixture.request("GET", "/status")
    assert code == 200
    assert status["status"] == "idle"
    assert status["running"] is False


def test_run_transitions_to_done(fixture: _Fixture) -> None:
    code, body = fixture.request("POST", "/run", {"game": "demo"})
    assert code == 202
    fixture.server._runner.join(timeout=5)  # type: ignore[union-attr]
    code, status = fixture.request("GET", "/status")
    assert status["status"] == "done"
    assert status["result"]["success"] is True
    assert status["game"] == "demo"


def test_run_validation_and_conflict(tmp_path: Path) -> None:
    release = threading.Event()

    def _run(request: RunRequest, should_stop: Callable[[], bool]) -> dict[str, Any]:
        del request
        release.wait(timeout=5)
        return {"success": True, "cancelled": should_stop()}

    fx = _Fixture(tmp_path, run_fn=_run)
    try:
        assert fx.request("POST", "/run", {"game": ""})[0] == 400
        assert fx.request("POST", "/run", {"game": "x", "max_steps": 0})[0] == 400
        assert fx.request("POST", "/run", {"game": "demo"})[0] == 202
        assert fx.request("POST", "/run", {"game": "demo"})[0] == 409  # уже идёт
        assert fx.request("POST", "/stop")[0] == 202
        release.set()
        fx.server._runner.join(timeout=5)  # type: ignore[union-attr]
        _, status = fx.request("GET", "/status")
        assert status["status"] == "cancelled"
    finally:
        release.set()
        fx.close()


def test_failed_run_marks_failed(tmp_path: Path) -> None:
    def _run(request: RunRequest, should_stop: Callable[[], bool]) -> dict[str, Any]:
        del request, should_stop
        raise RuntimeError("adb не найден")

    fx = _Fixture(tmp_path, run_fn=_run)
    try:
        fx.request("POST", "/run", {"game": "demo"})
        fx.server._runner.join(timeout=5)  # type: ignore[union-attr]
        _, status = fx.request("GET", "/status")
        assert status["status"] == "failed"
        assert "adb" in status["result"]["error"]
    finally:
        fx.close()


def test_stop_without_run_is_409(fixture: _Fixture) -> None:
    assert fixture.request("POST", "/stop")[0] == 409


def test_logs_tail(fixture: _Fixture) -> None:
    code, body = fixture.request("GET", "/logs?tail=5")
    assert code == 200
    assert body["lines"] and "boot" in body["lines"][0]


def test_unknown_endpoint_404(fixture: _Fixture) -> None:
    assert fixture.request("GET", "/nope")[0] == 404
    assert fixture.request("POST", "/nope", {})[0] == 404


def test_bad_json_400(fixture: _Fixture) -> None:
    req = urllib.request.Request(  # noqa: S310
        f"{fixture.base_url}/run", data=b"not-json", method="POST"
    )
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        urllib.request.urlopen(req, timeout=5)  # noqa: S310
    assert excinfo.value.code == 400


def test_token_auth(tmp_path: Path) -> None:
    fx = _Fixture(
        tmp_path,
        token="secret",
        run_fn=lambda request, should_stop: {"success": True},
    )
    try:
        assert fx.request("GET", "/health")[0] == 401
        assert fx.request("GET", "/health", token="wrong")[0] == 401
        assert fx.request("GET", "/health", token="secret")[0] == 200
        # ?token= тоже работает
        code, _ = fx.request("GET", "/health?token=secret")
        assert code == 200
    finally:
        fx.close()
