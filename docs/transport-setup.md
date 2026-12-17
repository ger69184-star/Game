# Настройка транспорта (V4)

Транспорт выбирается в `configs/default.yaml` (или поверх — в
`configs/<game>.yaml`), секция `transport.type`. Агент (perception/control/
planner) при смене транспорта **не меняется** — меняется источник
`AdbClient` (`control/transport.py::build_adb_client`).

## local_adb (по умолчанию) — ПК-эмулятор

```yaml
transport:
  type: local_adb
adb:
  executable: adb            # adb в PATH
  address: "127.0.0.1:5555"  # BlueStacks: Settings → Advanced → ADB;
                             # TODO(unknown): точный адрес/порт вашей сборки
```

1. Включить ADB в настройках эмулятора.
2. `adb connect 127.0.0.1:<port>` — адрес вписать в `adb.address`.
3. Проверка: `uv run python -m gameagent.perception.capture --dump`.

## network_adb — телефон-хост (Wi-Fi)

```yaml
transport:
  type: network_adb           # требует adb.address, иначе TransportError
adb:
  address: "192.168.1.10:5555"
```

1. Телефон: Developer options → Wireless debugging (или `adb tcpip 5555` с ПК).
2. Узнать IP телефона; адрес → `adb.address`.
3. Проверка: `python -m scripts.bench_transport --transport network_adb`.

## shizuku — без ПК (предпочтительнее для телефона, статус: заготовка)

```yaml
transport:
  type: shizuku
  shizuku_command: ["TODO-unknown"]   # реальный CLI/binder-раннер
```

Класс `ShizukuTransport` реализует протокол и покрыт тестами на
инжектируемом раннере; реальный способ запуска —
`TODO(unknown)`: Shizuku CLI/binder-интеграция (проверить на телефоне с
установленным Shizuku, документация Shizuku v13+). Без
`shizuku_command` — `TransportError` с инструкцией. Подключение к агенту
(`build_adb_client`) — TODO(unknown): AdbClient-адаптер поверх
ShizukuTransport.

## Замер шага: ПК-эмулятор vs телефон-хост

```bash
uv run python -m scripts.bench_transport --transport local_adb   --iters 20
uv run python -m scripts.bench_transport --transport network_adb --iters 20
```

Печатает таблицу (screencap и tap: median/p95, мс) — вписать сюда:

| transport | screencap med/p95, мс | tap med/p95, мс | когда замерено |
|---|---|---|---|
| local_adb | TODO(unknown) | TODO(unknown) | на машине пользователя |
| network_adb | TODO(unknown) | TODO(unknown) | на машине пользователя |

Без устройства скрипт завершается кодом 2 с инструкцией — это ожидаемо
(песочница без ADB).
