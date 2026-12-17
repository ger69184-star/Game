# gameagent — автономный агент для прохождения офферов (MVP)

Приложение автоматически проходит игровые офферы (TapJoy-типа) на
Android-эмуляторе: запускает игру, «видит» экран (снимок → OCR → классификатор
состояния), принимает решения и доводит оффер до `completed`. После каждой
сессии сохраняются траектории (состояние → действие → результат), на которых
агент учится застревать реже. Планирование верхнего уровня опирается на гайды
из интернета (RAG), исполнение — на детерминированные скрипты и FSM.

> Статус: **M0 — каркас** ✅, **M1 — восприятие**, **M2 — FSM-агент**,
> **V2.1 — данные/BC/награды** ✅, **V2.2 — transfer/RAG v2** ✅,
> **V2.3 — триаж/self-healing** ✅, **V3 — humanizer** ✅ и
> **V4 — транспорт** ✅ (по коду):
> траектории v2, Dataset+parquet, BC PyTorch→ONNX, награды, куррикулум,
> приоритетный буфер; канонические состояния + transfer, RAG v2;
> валидация ввода, self-healing FSM, triage+репро, hypothesis (CI 200),
> шаблон бага; humanizer-прокси (логнормальные задержки, промахи,
> «передумал», усталость/ночь) + DoD-метрики KS/энтропия/n-граммы
> (`docs/metrics/humanizer_dod.md`); транспорт LocalADB/NetworkADB/Shizuku
> (выбор `transport.type`, замер — `scripts/bench_transport.py`,
> `docs/transport-setup.md`);
> **V5 — награда и сервер Termux** ✅ (по коду): анти-«гонка на скорость»
> (скорость только в полосе, «подозрительно быстро» — штраф) —
> `docs/algorithms/reward.md`; HTTP-сервер агента (`gameagent serve`,
> `/health /status /run /stop /logs`) для запуска с телефона —
> `docs/termux-setup.md`.
> Валидация на эмуляторе (классификатор ≥5 состояний, прогон оффера до
> `completed`) — ждёт BlueStacks + установленной игры.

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
| PaddleOCR / pytesseract | 3.8.0 / 0.3.13 | OCR (основной + фолбэк) |
| OpenCV | 4.10.0.84 (headless) | детекция UI по шаблонам |
| scikit-learn | 1.9.1 | классификатор состояний |
| torch / onnxruntime / onnx | 2.16.0 / 1.32.0 / 1.23.2 | imitation learning (V2.1): обучение → ONNX-инференс |
| pyarrow | 26.0.1 | архив траекторий в parquet (V2.1) |
| sqlite-vec | 0.1.9 | векторная БД гайдов/траекторий (V2.2 RAG v2) |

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
data/registry/           # V2.2: state_mapping/<game>.yaml, индекс траекторий (в git — только маппинги)
humanizer/               # V3: config.yaml — стартовые параметры (требуют калибровки)
docs/                    # architecture.md, отчёты вех (M3+)
logs/                    # gameagent.log (JSON), frames/, trajectories/ (не в git)
scripts/dev_check.sh     # локальный прогон CI-проверок
src/gameagent/
├── config.py            # YAML + GAMEAGENT_* env + base-merge, валидация (ConfigError)
├── logging_setup.py     # structlog → logs/gameagent.log
├── models.py            # DTO + схема траекторий v2 (SCHEMA_VERSION, action_key, policy_version)
├── build.py             # get_build_hash → поле build_hash траекторий (V2.1)
├── device.py            # AdbClient + SubprocessAdbClient (все вызовы с таймаутами)
├── offer_runner.py      # сборка агента + CLI `gameagent run-offer`
├── perception/          # M1: захват, OCR (Paddle→Tesseract), детекция, классификаторы
├── control/             # M2: AdbInputDriver, джиттер, recovery;
│                        # V4: transport.py (Transport, LocalADB/NetworkADB/Shizuku)
├── humanizer/           # V3: прокси «как человек» + метрики DoD (KS/энтропия/n-gram)
├── planner/             # M2: FsmOfferExecutor; V2.1: curriculum;
│                        # V2.2: transfer (канон. состояния), rag (sqlite-vec)
├── learning/            # V2.1: dataset (parquet), reward, bc (PyTorch→ONNX),
│                        #        replay (приоритетный буфер), humanlog (F9-журнал)
scripts/
├── dev_check.sh         # линт+тесты (CI-проверки локально)
├── record_human.py      # V2.1: запись действий человека → logs/human/<date>.jsonl
├── metrics_report.py    # V2.1/V2.2: отчёт + --first-n (метрика «до/после»)
├── triage.py            # V2.3: классификация инцидентов лога + репро-заготовки
├── repro/<id>.py        # V2.3: репро инцидента (фикс без него не принимается)
└── calibrate_humanizer.py # V3: калибровка параметров + DoD-сравнение (--fit/--compare)
tests/                   # юнит-тесты без эмулятора; @pytest.mark.emu — интеграционные
.github/workflows/ci.yml # ruff check, ruff format --check, mypy, pytest
```

## Быстрый старт

```bash
uv sync --locked --all-groups --all-extras   # ПК: всё, включая train/paddle
uv sync --locked             # телефон (Termux): только ядро — без torch/paddle
./scripts/dev_check.sh          # ruff + mypy + pytest — ровно то, что в CI (с extras)
uv run pytest -m "not emu"      # только юнит-тесты
uv run pytest -m emu            # интеграционные (нужен запущенный эмулятор; в CI не идут)

# Разведка кадра с эмулятора (M1): снимок PNG + распознанные поля в JSON
uv run python -m gameagent.perception.capture --dump [--config configs/<game>.yaml]

# Прогон оффера FSM-агентом (M2): configs/<game>.yaml + лог в logs/trajectories/
uv run python -m gameagent run-offer --game <id> [--max-steps 200] [--step-timeout 60]

# V5: HTTP-сервер агента (Termux/ПК), см. docs/termux-setup.md
uv run python -m gameagent serve --host 0.0.0.0 --port 8080

# V2.1: запись действий человека для BC (нужен pynput — Windows/macOS)
uv run python -m scripts.record_human --out logs/human
# V2.1/V2.2: отчёт по траекториям; --first-N — success rate первых N
# сессий по политике (метрика «до/после»)
uv run python -m scripts.metrics_report [--archive] [--first-n 10]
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
- Секция `reward` (V5): `success_bonus`, полоса скорости
  `speed_min_s..speed_bonus_threshold_s`, `rush_penalty`,
  `clean_run_bonus` — формула и калибровка: `docs/algorithms/reward.md`.
- Неизвестные ключи в YAML — ошибка (`extra="forbid"`): опечатки видны сразу.

## Логи

- `logs/gameagent.log` — JSON-строки structlog: `timestamp`, `level`, `event`
  и произвольные поля шага (`state`, `action`, `outcome`, …).
- `logs/trajectories/*.jsonl` — траектории сессий (M2), схема v2 (V2.1:
  `reward`, `session_id`, `build_hash`, `policy_version`, `total_reward`);
  `logs/human/<date>.jsonl` — журнал действий человека (V2.1, для BC);
  `logs/frames/` — дампы кадров для разметки. Каталог `logs/` в `.gitignore`.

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
| **V2.1** | Данные и BC: схема траекторий v2, Dataset+parquet, `record_human`, BC PyTorch→ONNX, награды, куррикулум, приоритетный буфер | pytest зелёный; baseline top-1/top-3 в `docs/metrics/bc_baseline.md` | ✅ **по коду** (реальные данные — на хосте) |
| **V2.2** | Канонические состояния + маппинг (`data/registry/state_mapping/`), transfer-политика (REWARD/AD), RAG v2 (sqlite-vec), метрика `--first-n` | success rate первых N сессий до/после | ✅ **по коду** (замер — на реальных сессиях) |
| **V2.3** | `scripts/triage.py` + репро, hypothesis (CI 200 / nightly полный), валидация входа control, self-healing FSM (`max_stall_steps`), шаблон бага | DoD V2-таблица `docs/metrics/v2_dod.md` по 6 метрикам | ✅ **по коду**; заполнение таблицы — реальными прогонами |
| **M3/RAG** | Планировщик: скрапер гайдов → векторная БД, RAG+LLM, вызов из FSM на неизвестном экране | LLM/RAG реально помогает на новом экране | ⬜ (входит в V2.2 RAG v2) |
| **V3** | humanizer: прокси над control, логнормальные задержки, `calibrate_humanizer` | KS/энтропия/n-граммы сходятся (`humanizer_dod.md`) | ✅ **по коду**; замер — реальным референсом |
| **V4** | transport: протокол, LocalADB/NetworkADB/Shizuku, `transport.type`, замер шага | замер «ПК-эмулятор vs телефон» в `docs/transport-setup.md` | ✅ **по коду**; таблица замера — на устройствах |
| **V5** | награда анти-«гонка на скорость» + HTTP-сервер для Termux (`serve`) | pytest зелёный; `gameagent serve` отвечает по HTTP (реальный прогон — на телефоне) | ✅ **по коду**; прогон сервера — на устройстве |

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
