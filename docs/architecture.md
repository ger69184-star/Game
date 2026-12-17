# Архитектура gameagent (M0)

Четыре независимых модуля общаются через явные `Protocol`-интерфейсы
(`*/interfaces.py`) и общие DTO (`src/gameagent/models.py`). Низкоуровневый
`AdbClient` (`src/gameagent/device.py`) — общая инфраструктурная прослойка
для perception (захват) и control (ввод), не пятый предметный модуль.

## Модули

| Модуль | Отвечает за | Интерфейсы (M0) | Реализация приходит |
|---|---|---|---|
| `perception` | захват экрана, OCR, детекция UI, классификатор состояний | `ScreenCapturer`, `OcrEngine`, `ElementDetector`, `StateClassifier` | ✅ M1 (валидация на эмуляторе pending) |
| `control` | ввод через ADB, джиттер, детектор наград, recovery | `InputDriver`, `Jitter`, `RewardDetector`, `Recovery` | ✅ M2 |
| `planner` | FSM-исполнитель + RAG/LLM-планировщик | `OfferExecutor`, `Planner`, `GuideRetriever` | ✅ FSM (M2); RAG — M3 |
| `learning` | траектории, self-critique, индекс опыта | `TrajectoryStore`, `SelfCritic`, `ExperienceIndex` | ✅ `JsonlTrajectoryStore` (M2); M3/M4 — далее |

## Поток данных

```
                 Frame (PNG + ts)
  perception ─────────────────────────────┐
      │  ScreenState                      │
      ▼                                   │
  planner ──── Action ───► control ── adb ──► эмулятор
      │                      │
      │  OfferResult         │  RewardEvent
      ▼                      ▼
  learning ◄──── StepRecord/Trajectory (logs/trajectories/*.jsonl)
```

- **M2**: `OfferExecutor` (FSM) крутится по `ScreenState` → `Action`, пока
  `RewardDetector` не поймает награду или не упрётся в `max_steps`/таймаут.
- **M3**: когда FSM не знает состояние — зовётся `Planner.decide`
  (RAG по базе гайдов через `GuideRetriever` + LLM из `llm`-секции конфига).
- **M4**: `ExperienceIndex.similar_steps(game_id, state)` отдаёт похожие
  шаги из прошлых сессий для imitation learning и дообучения классификатора.

## Правила, которые защищает эта структура

1. Всё игровое/эмуляторное — в `configs/<game>.yaml`, не в коде.
   Координат в коде нет: `Action.point` приходит из конфига или детектора.
2. Никаких блокирующих циклов: `OfferExecutor.run` принимает
   `max_steps` и `step_timeout_s`, `AdbClient.shell` — `timeout_s`.
3. Ошибки ввода/захвата — исключения уровнем ниже планировщика
   (`AdbError`, `ConfigError`), агент логирует и продолжает, не падает.
4. Каждый шаг логируется: timestamp, state, action, outcome
   (`StepRecord` → JSONL; `structlog` → `logs/gameagent.log`).
5. Тесты на эмуляторе помечаются `@pytest.mark.emu` и в CI не запускаются;
   сама фича при этом пишется полностью, не скелетом.
6. Незакрытые вопросы фиксируются как `# TODO(unknown): <что найти>` —
   без «заглушек без пометки».

## Точки расширения M1–M4

- **M1 ✅**: `SubprocessAdbClient` (subprocess), `AdbScreenCapturer`
  (screencap), `PaddleOcrEngine` → `TesseractOcrEngine` (фолбэк),
  `TemplateElementDetector` (шаблоны OpenCV), `RuleStateClassifier` +
  `SklearnStateClassifier` (≥5 состояний из `game.states`).
- **M2 ✅**: `AdbInputDriver` + `HumanizedInputDriver`/`GaussianJitter`,
  `OcrRewardDetector`, `FsmOfferExecutor` (политика из `game.policy`),
  `JsonlTrajectoryStore` (JSONL), `DeviceRecovery` (переподключение +
  перезапуск через `emulator.restart_command`, таймауты везде).
- **M3**: скрапер гайдов → векторная БД, `GuideRetriever`, `Planner` (LLM),
  `SelfCritic` → `docs/reports/`.
- **M4**: `ExperienceIndex`, imitation learning, дообучение классификатора,
  метрика success rate «до/после».
