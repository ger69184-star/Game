"""HTTP-сервер агента (V5): запуск/статус/логи с телефона через Termux.

Сценарий (docs/termux-setup.md): проект настраивается на ПК, затем ПК
выключается — сервер, агент и логи остаются на телефоне в Termux.

Эндпоинты (JSON):
    GET  /health          — живость + build_hash
    GET  /status          — idle|running|done|failed|cancelled + последний результат
    POST /run             — {"game": "<id>", "max_steps": 200, ...} → 202/409/400
    POST /stop            — кооперативная остановка текущего прогона
    GET  /logs?tail=50    — хвост logs/gameagent.log

Авторизация: если задан token (аргумент --token или env
GAMEAGENT_SERVER_TOKEN), каждый запрос требует `Authorization: Bearer`
или `?token=`. Без токена сервер открыт — на публичной сети не запускать.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from gameagent.build import get_build_hash
from gameagent.logging_setup import get_logger

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8080
_DEFAULT_LOG_PATH = Path("logs/gameagent.log")

Log = get_logger("server")


@dataclass(slots=True)
class RunRequest:
    """Параметры прогона из POST /run."""

    game: str
    max_steps: int = 200
    step_timeout_s: float = 60.0


@dataclass(slots=True)
class ServerState:
    """Состояние сервера (потокобезопасно через lock агента)."""

    status: str = "idle"  # idle | running | done | failed | cancelled
    request: RunRequest | None = None
    result: dict[str, Any] | None = None
    started_at: float | None = None
    finished_at: float | None = None
    stop_reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "game": self.request.game if self.request else None,
            "result": self.result,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "stop_reason": self.stop_reason,
        }


RunFn = Callable[[RunRequest, Callable[[], bool]], dict[str, Any]]


class AgentServer:
    """Тонкая обёртка над ThreadingHTTPServer с состоянием прогона."""

    def __init__(
        self,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        token: str | None = None,
        run_fn: RunFn | None = None,
        log_path: Path | str = _DEFAULT_LOG_PATH,
        build_hash_fn: Callable[[], str] = get_build_hash,
        now: Callable[[], float] = time.time,
    ) -> None:
        self._host = host
        self._port = port
        self._token = token or os.environ.get("GAMEAGENT_SERVER_TOKEN") or None
        self._run_fn = run_fn if run_fn is not None else offer_run_fn
        self._log_path = Path(log_path)
        self._build_hash_fn = build_hash_fn
        self._now = now
        self._lock = threading.Lock()
        self._state = ServerState()
        self._stop_event = threading.Event()
        self._runner: threading.Thread | None = None
        self._httpd: _Httpd | None = None

    # --- состояние ---------------------------------------------------------
    @property
    def url(self) -> str:
        if self._httpd is None:
            return f"http://{self._host}:{self._port}"
        return f"http://{self._host}:{self._httpd.server_address[1]}"

    def status(self) -> dict[str, Any]:
        with self._lock:
            payload = self._state.as_dict()
        payload["build"] = self._build_hash_fn()
        payload["running"] = self._state.status == "running"
        return payload

    def start_run(self, request: RunRequest) -> tuple[int, dict[str, Any]]:
        """Запустить прогон в фоне; 409, если уже идёт."""
        if not request.game.strip():
            return 400, {"error": "game обязателен"}
        if request.max_steps < 1 or request.step_timeout_s <= 0:
            return 400, {"error": "max_steps >= 1 и step_timeout_s > 0"}
        with self._lock:
            if self._state.status == "running":
                return 409, {"error": "прогон уже идёт", **self._state.as_dict()}
            self._state = ServerState(
                status="running",
                request=request,
                started_at=self._now(),
            )
            self._stop_event.clear()
        thread = threading.Thread(target=self._run, args=(request,), daemon=True)
        thread.start()
        self._runner = thread
        Log.info("run_started", game=request.game, max_steps=request.max_steps)
        return 202, {"status": "running", "game": request.game}

    def stop_run(self) -> tuple[int, dict[str, Any]]:
        """Кооперативная остановка: should_stop увидит событие на шаге FSM."""
        with self._lock:
            status = self._state.status
        if status != "running":
            return 409, {"error": "прогон не идёт", "status": status}
        self._stop_event.set()
        Log.info("run_stop_requested")
        return 202, {"status": "stopping"}

    def tail_logs(self, n: int = 50) -> list[str]:
        if not self._log_path.is_file():
            return []
        lines = self._log_path.read_text(encoding="utf-8").splitlines()
        return lines[-max(1, min(n, 500)) :]

    def _run(self, request: RunRequest) -> None:
        try:
            result = self._run_fn(request, self._stop_event.is_set)
            status = "cancelled" if result.get("cancelled") else "done"
            if not result.get("cancelled") and not result.get("success"):
                status = "failed"
        except Exception as exc:  # noqa: BLE001 — сервер не должен падать
            Log.error("run_failed", game=request.game, error=str(exc))
            result = {"success": False, "error": str(exc)}
            status = "failed"
        with self._lock:
            self._state.status = status
            self._state.result = result
            self._state.finished_at = self._now()
        Log.info("run_finished", game=request.game, status=status)

    # --- HTTP --------------------------------------------------------------
    def _authorize(self, handler: BaseHTTPRequestHandler) -> bool:
        if not self._token:
            return True
        header = handler.headers.get("Authorization", "")
        supplied = header.removeprefix("Bearer ").strip()
        if not supplied:
            query = parse_qs(urlparse(handler.path).query)
            supplied = (query.get("token") or [""])[0]
        return supplied == self._token

    def serve_forever(self) -> None:
        self._httpd = _Httpd((self._host, self._port), _Handler)
        self._httpd.agent = self
        Log.info("server_listening", url=self.url, auth=bool(self._token))
        try:
            self._httpd.serve_forever()
        finally:
            self._httpd.server_close()

    def start_background(self) -> None:
        """Поднять сервер в фоновом потоке (для тестов/встраивания)."""
        self._httpd = _Httpd((self._host, self._port), _Handler)
        self._httpd.agent = self
        thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        thread.start()
        Log.info("server_listening", url=self.url, auth=bool(self._token))

    def shutdown(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


class _Httpd(ThreadingHTTPServer):
    daemon_threads = True
    agent: AgentServer


class _Handler(BaseHTTPRequestHandler):
    server: _Httpd

    def _send(self, code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _reject_auth(self) -> None:
        self._send(401, {"error": "нужен Authorization: Bearer <token> или ?token="})

    def do_GET(self) -> None:  # noqa: N802 — API http.server
        agent = self.server.agent
        if not agent._authorize(self):  # noqa: SLF001
            self._reject_auth()
            return
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self._send(200, {"status": "ok", "build": agent._build_hash_fn()})  # noqa: SLF001
            return
        if parsed.path == "/status":
            self._send(200, agent.status())
            return
        if parsed.path == "/logs":
            query = parse_qs(parsed.query)
            try:
                tail = int((query.get("tail") or ["50"])[0])
            except ValueError:
                tail = 50
            self._send(200, {"lines": agent.tail_logs(tail)})
            return
        self._send(404, {"error": f"нет эндпоинта {parsed.path}"})

    def do_POST(self) -> None:  # noqa: N802 — API http.server
        agent = self.server.agent
        if not agent._authorize(self):  # noqa: SLF001
            self._reject_auth()
            return
        parsed = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw or b"{}")
            if not isinstance(data, dict):
                raise ValueError("тело — JSON-объект")
        except (ValueError, json.JSONDecodeError) as exc:
            self._send(400, {"error": f"битое тело запроса: {exc}"})
            return
        if parsed.path == "/run":
            request = RunRequest(
                game=str(data.get("game", "")),
                max_steps=int(data.get("max_steps", 200)),
                step_timeout_s=float(data.get("step_timeout_s", 60.0)),
            )
            code, payload = agent.start_run(request)
            self._send(code, payload)
            return
        if parsed.path == "/stop":
            code, payload = agent.stop_run()
            self._send(code, payload)
            return
        self._send(404, {"error": f"нет эндпоинта {parsed.path}"})

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        Log.debug("http", message=format % args)


def offer_run_fn(request: RunRequest, should_stop: Callable[[], bool]) -> dict[str, Any]:
    """Реальный прогон: конфиг игры → build_executor → FSM (по требованию).

    Импорты внутри функции: сервер стартует и без тяжёлых зависимостей.
    """
    from gameagent.config import DEFAULT_CONFIG_PATH, load_config  # noqa: PLC0415
    from gameagent.offer_runner import build_executor, game_config_path  # noqa: PLC0415

    cfg = load_config(game_config_path(request.game), base=DEFAULT_CONFIG_PATH)
    executor = build_executor(cfg, should_stop=should_stop)
    goal = cfg.game.offer_goal if cfg.game else ""
    result = executor.run(goal, max_steps=request.max_steps, step_timeout_s=request.step_timeout_s)
    return {
        "success": result.success,
        "steps": result.steps,
        "final_state": result.final_state,
        "reason": result.reason,
        "cancelled": result.reason == "cancelled",
    }


def main(argv: list[str] | None = None) -> int:
    """`gameagent serve` — точка входа (делегируется из offer_runner)."""
    import argparse  # noqa: PLC0415

    parser = argparse.ArgumentParser(description="HTTP-сервер агента (V5)")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--token", default=None, help="или env GAMEAGENT_SERVER_TOKEN")
    args = parser.parse_args(argv)
    server = AgentServer(host=args.host, port=args.port, token=args.token)
    print(f"Слушаю {server.url} (auth={'да' if server._token else 'нет'})")  # noqa: SLF001
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nостановлено.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
