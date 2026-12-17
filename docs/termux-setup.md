# Запуск агента на телефоне через Termux (V5)

Сценарий: настроили агента на ПК (конфиги, эмулятор, тесты), выключили ПК —
всё держится на телефоне: HTTP-сервер агента поднимается в Termux и отвечает
по сети.

## Установка (один раз)

```bash
pkg update && pkg install -y python git
pip install uv                      # или: pip install --user uv
git clone <url-репозитория> ~/Game && cd ~/Game
uv sync --locked                    # ядро агента; extras НЕ нужны (см. ниже)
```

Почему `uv.lock` без extras: тяжёлые пакеты (paddle, torch) вынесены в
опциональные группы `paddle`/`train` — они нужны только для офлайн-OCR и
обучения на ПК/десктопе. На телефоне работает ядро + OCR через tesseract.

## OCR на телефоне

- OCR-движок выбирается лениво (`gameagent.perception.ocr`): без paddle
  используется `pytesseract` — поставьте `pkg install tesseract`.
- PaddleOCR на ARM тяжёлый (см. TODO(unknown): проверить aarch64-пакеты
  paddlepaddle) — на телефоне tesseract, качество ниже, но без сетевых
  зависимостей в рантайме.

## Управление игрой на самом телефоне (граница сценария)

Сейчас V4-транспорты работают по ADB (к ПК/эмулятору). Чтобы управлять
игрой, запущенной на этом же телефоне, нужен другой транспорт:

- **Shizuku** — доступ к `input tap`/`input swipe` без root;
  TODO(unknown): реализовать `device.py` поверх Shizuku (service binder),
  проверка — запустить `shizuku` и дернуть `adb shell` через `shizuku adb`.
- **Root** — прямой `/system/bin/input`.

Точка интеграции — интерфейс `control/transport.py` (`AdbTransport`),
достаточно реализовать тот же интерфейс.

## Подъём сервера

```bash
cd ~/Game
export GAMEAGENT_SERVER_TOKEN="сложноеСекретноеСлово"   # опционально, но рекомендуется
uv run --no-sync python -m gameagent serve --host 0.0.0.0 --port 8080
```

Проверка (с ПК в той же сети, `IP-телефона` смотрите в настройках Wi-Fi):

```bash
curl http://<IP-телефона>:8080/health
curl -H "Authorization: Bearer сложноеСекретноеСлово" \
     -X POST http://<IP-телефона>:8080/run -d '{"game": "match_masters"}'
curl http://<IP-телефона>:8080/status
curl "http://<IP-телефона>:8080/logs?tail=30"
curl -X POST http://<IP-телефона>:8080/stop
```

Состояние в `ServerState`: `idle → running → done|failed|cancelled`;
`POST /stop` останавливает текущий прогон (FSM завершает шаг с reason
`cancelled`). Логи — `~/Game/logs/gameagent.log`, отдаются через `/logs`.

## Автозапуск (после перезагрузки телефона)

Termux:Boot (F-Droid) → `~/.termux/boot/start-gameagent.sh`:

```bash
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
cd ~/Game && export GAMEAGENT_SERVER_TOKEN="слово"
uv run --no-sync python -m gameagent serve --host 0.0.0.0 --port 8080 \
  >> ~/Game/logs/serve.log 2>&1 &
```

## Модель данных на телефоне

- SQLite с `sqlite-vec` (плагин под aarch64 — пакет `sqlite-vec` из PyPI,
  wheels есть; проверка: `uv run python -c "import sqlite_vec"`).
- Детектор наград (V5) смотрит в `data/registry/events/rewards/` — файлы
  можно синхронизировать с ПК (adb pull/rsync) или писать на месте через
  `scripts/record_human.py`.
