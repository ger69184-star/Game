# gameagent — автономный агент для прохождения офферов (MVP)

Приложение автоматически проходит игровые офферы (TapJoy-типа) на
Android-эмуляторе: запускает игру, «видит» экран (снимок → OCR → классификатор
состояния), принимает решения и доводит оффер до `completed`. После каждой
сессии сохраняются траектории (состояние → действие → результат), на которых
агент учится застревать реже. Планирование верхнего уровня опирается на гайды
из интернета (RAG), исполнение — на детерминированные скрипты и FSM.

> Статус: **M0 — каркас** ✅. **M1 — восприятие** и **M2 — FSM-агент**:
> код и тесты готовы, валидация на эмуляторе (классификатор ≥5 состояний,
> прогон оффера до `completed`) — ждёт BlueStacks + установленной игры.

## Схема проекта

```
                        ┌──────────────────────────────────────────────┐
                        │                  configs/                   │
                        │  default.yaml · <game>.yaml (M1) · env-перем.│
                        └───────────────────┬──────────────────────────┘
                                            │ load_config() (pydantic)
                                            ▼
 ┌────────────┐  Frame   ┌──────────────┐  Action  ┌──────────────┐
 │ perception │ ───────► │   planner    │ ───────► │   control    │
 │ захват,    │          │ FSM (M2) +   │          │ tap/swipe/   │
 │ OCR, UI,   │ Screen-  │ RAG/LLM      │ Reward-  │ text, jitter │
 │ классифик. │ State    │ (M3)         │ Event    │ (M2)         │
 └─────┬──────┘          └──────┬───────┘          └──────┬───────┘
       │                        │                         │ AdbClient
       │                        ▼                         ▼ (device.py)
       │                 ┌──────────────┐          adb subprocess
       └────────────────►│   learning   │          ┌──────────────┐
         StepRecord      │ траектории,  │          │ Android-     │
         /Trajectory     │ critique,    │          │ эмулятор     │
         (M2+)           │ опыт (M4)    │          │ (LDPlayer/…) │
                         └──────────────┘          └──────────────┘
```

Модули общаются только через `Protocol`-интерфейсы (`src/gameagent/*/interfaces.py`)
и общие DTO (`src/gameagent/models.py`) — детали реализации не пересекают
границы модулей. Подробности — [docs/architecture.md](docs/architecture.md).

## Стек (версии зафиксированы в `pyproject.toml`, «latest» не используется)

| Компонент | Версия | Назначение |
|---|---|---|
| Python | `>=3.11` (разработка на 3.11.x, см. `.python-version`) | базовый язык |
| pydantic | 2.14.4 | валидация конфигурации |
| PyYAML | 6.0.5 | чтение `configs/*.yaml` |
| structlog | 26.1.0 | JSON-логи в `logs/` |
| pytest | 9.2.0 | тесты (медленные — с маркером `emu`) |
| ruff | 0.17.7 | линт + формат |
| mypy | 2.5.0 (`strict`) | типизация |
| PaddleOCR / Tesseract | фиксируются в M1 | OCR (основной + фолбэк) |
| OpenCV | фиксируется в M1 | детекция UI по шаблонам (YOLO — M4) |
| scikit-learn / ONNX | фиксируется в M1 | классификатор состояний |
| ChromaDB / sqlite-vec | фиксируется в M3 | векторная БД гайдов |

**Почему uv, а не poetry.** Выбран [uv](https://github.com/astral-sh/uv):
он закрывает весь цикл одним бинарником (создание окружения, разрешение и
установка зависимостей из `uv.lock`, запуск команд), работает на порядки
быстрее poetry и почти без кэша-промахов, а закоммиченный `uv.lock` даёт
детерминичную сборку и в CI (`uv sync --locked` падает при любом расхождении).
Poetry делает то же, но медленнее и с лишним слоем абстракций; pip + pip-tools
потребовал бы отдельного инструмента под lock. Выбор закреплён тем, что CI
официально использует `astral-sh/setup-uv`.

## Структура репозитория

```
configs/                 # default.yaml + <game>.yaml (M1); секреты только в env
docs/                    # architecture.md, отчёты вех (M3+)
logs/                    # gameagent.log (JSON), frames/, trajectories/ (не в git)
scripts/dev_check.sh     # локальный прогон CI-проверок
src/gameagent/
├── config.py            # YAML + GAMEAGENT_* env + base-merge, валидация (ConfigError)
├── logging_setup.py     # structlog → logs/gameagent.log
├── models.py            # общие DTO (Frame, ScreenState, Action, Trajectory, …)
├── device.py            # AdbClient + SubprocessAdbClient (все вызовы с таймаутами)
├── offer_runner.py      # сборка агента + CLI `gameagent run-offer`
├── perception/          # M1: захват, OCR (Paddle→Tesseract), детекция, классификаторы
├── control/             # M2: AdbInputDriver, джиттер, детектор награды, recovery
├── planner/             # M2: FsmOfferExecutor; M3: RAG/LLM-планировщик
└── learning/            # M2: JsonlTrajectoryStore; M3: critique; M4: опыт
tests/                   # юнит-тесты без эмулятора; @pytest.mark.emu — интеграционные
.github/workflows/ci.yml # ruff check, ruff format --check, mypy, pytest
```

## Быстрый старт

```bash
uv sync --locked --all-groups   # окружение из uv.lock (Python берётся из .python-version)
./scripts/dev_check.sh          # ruff + mypy + pytest — ровно то, что в CI
uv run pytest -m "not emu"      # только юнит-тесты
uv run pytest -m emu            # интеграционные (нужен запущенный эмулятор; в CI не идут)

# Разведка кадра с эмулятора (M1): снимок PNG + распознанные поля в JSON
uv run python -m gameagent.perception.capture --dump [--config configs/<game>.yaml]

# Прогон оффера FSM-агентом (M2): configs/<game>.yaml + лог в logs/trajectories/
uv run python -m gameagent run-offer --game <id> [--max-steps 200] [--step-timeout 60]
```

## Конфигурация

- База — [`configs/default.yaml`](configs/default.yaml); игровая секция будет
  жить в `configs/<game>.yaml` (M1). Всё, что зависит от игры, версии
  эмулятора и ADB — только там, не в коде.
- Переопределение через env: `GAMEAGENT_<СЕКЦИЯ>_<ПОЛЕ>`, например
  `GAMEAGENT_ADB_SERIAL=emulator-5554`, `GAMEAGENT_LOGGING_LEVEL=DEBUG`,
  `GAMEAGENT_OCR_LANGUAGES=ru,en` (tuple — через запятую).
- Секреты — только в env: LLM-ключ читается из переменной, имени которой
  `llm.api_key_env` (по умолчанию `GAMEAGENT_LLM_API_KEY`); в YAML его нет.
- Неизвестные ключи в YAML — ошибка (`extra="forbid"`): опечатки видны сразу.

## Логи

- `logs/gameagent.log` — JSON-строки structlog: `timestamp`, `level`, `event`
  и произвольные поля шага (`state`, `action`, `outcome`, …).
- `logs/trajectories/*.jsonl` — траектории сессий (M2); `logs/frames/` —
  дампы кадров для разметки. Каталог `logs/` в `.gitignore`.

## Тесты и CI

- CI (`push` и `pull_request`): `ruff check` → `ruff format --check` →
  `mypy src tests` (strict) → `pytest -m "not emu"`.
- Маркер `@pytest.mark.emu` — тесты, которым нужен реальный эмулятор;
  в CI они исключаются (`--strict-markers` в настройках pytest).

## Ветвление и коммиты

- Основная ветка — `main`; фичи — `feat/<веха>` (например, `feat/m1-perception`)
  через PR в `main`.
- Коммиты в стиле Conventional Commits: `feat(m1): …`, `fix(control): …`,
  `test(config): …`, `chore(ci): …`.
- Каждая веха закрывается только после выполнения её definition of done
  и зелёных тестах; отчёт по вехе — в формате из `docs/`.

## Карта вех

| Веха | Содержание | Definition of done | Статус |
|---|---|---|---|
| **M0** | Каркас: 4 модуля с `Protocol`, конфиг-загрузчик, логгер, скелет-тесты, CI | репо собирается, CI зелёный | ✅ **готово** |
| **M1** | Восприятие: захват ADB, OCR (Paddle→Tesseract), детекция шаблонами, классификатор ≥5 состояний, CLI `--dump` | классификатор стабильно различает 5+ состояний на конкретной игре | 🛠 код+тесты готовы, нужен прогон на эмуляторе |
| **M2** | FSM-агент: control (tap/swipe + джиттер), детектор награды, `run-offer`, JSONL-траектории, recovery | один оффер проходится до `completed` под наблюдением | 🛠 код+тесты готовы, нужен прогон на эмуляторе |
| **M3** | Планировщик: скрапер гайдов → векторная БД, RAG+LLM, вызов из FSM на неизвестном экране, self-critique | LLM/RAG реально помогает на новом экране | ⬜ не начат |
| **M4** | Обучение: индекс траекторий, imitation learning, дообучение, success rate «до/после» | агент показывает улучшение на повторных сессиях | ⬜ не начат |

## Решения перед M1 (зафиксированы 2026-12-17)

1. **Игры — мультиигровая платформа** («все игры»): каждая игра описывается
   своим `configs/<game>.yaml` (id, пакет, состояния, шаблоны, ключевые
   слова), код игры-специфичен только через конфиг. Валидация M1
   (классификатор ≥5 состояний) — на первой установленной на эмулятор игре.
2. **Эмулятор — BlueStacks 5.** ADB включается в настройках
   (Advanced → Android Debug Bridge); адрес подключения фиксируется в
   `adb.address` конфига — `# TODO(unknown): точный адрес/порт ADB
   BlueStacks, проверить при подключении к машине`.
3. **Репозиторий — отдельный `ger69184-star/gameagent`** (история
   переносится из `ger69184-star/Game`, M0 уже там смержен).
4. **On-device — в перспективе.** MVP и ближайшие вехи — ПК-эмулятор;
   интерфейс `gameagent.device` и захват держим переносимыми, без привязок
   к ПК-специфике.

## Лицензия

MIT — см. [LICENSE](LICENSE).
