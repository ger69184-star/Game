#!/usr/bin/env python3
"""Start a small local HTTP server for the game and open it in a browser."""

from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import webbrowser


GAME_DIR = Path(__file__).resolve().parent


class LocalGameServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch Bear Kingdom in your web browser.")
    parser.add_argument("--port", type=int, default=0, help="port to use (0 chooses an available port)")
    parser.add_argument("--no-browser", action="store_true", help="start the server without opening a browser")
    args = parser.parse_args()

    handler = partial(SimpleHTTPRequestHandler, directory=str(GAME_DIR))
    with LocalGameServer(("127.0.0.1", args.port), handler) as server:
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        print(f"Медвежье Королевство запущено: {url}", flush=True)
        if not args.no_browser and not webbrowser.open(url, new=2):
            print("Не удалось открыть браузер автоматически. Перейдите по ссылке выше.", flush=True)
        print("Чтобы остановить сервер, нажмите Ctrl+C.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nЛокальный сервер остановлен.", flush=True)


if __name__ == "__main__":
    main()
