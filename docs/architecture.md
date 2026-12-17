# Архитектура gameagent (M0)

Четыре независимых модуля общаются через явные `Protocol`-интерфейсы
(`*/interfaces.py`) и общие DTO (`src/gameagent/models.py`). Низкоуровневый
`AdbClient` (`src/gameagent/device.py`) — общая инфраструктурная прослойка
для perception (захват) и control (ввод), не пятый предметный модуль.

## Модули

| Модуль | Отвечает за | Интерфейсы (M0) | Реализация приходит |
|---|---|---|---|
| `perception` | захват экрана, OCR, детекция UI, классификатор состояний | `ScreenCapturer`, `OcrEngine`, `ElementDetector`, `StateClassifier` | M1 |
| `control` | ввод через ADB, джиттер, детектор наград | `InputDriver`, `Jitter`, `RewardDetector` | M2 |
| `planner` | FSM-исполнитель + RAG/LLM-планировщик | `OfferExecutor`, `Planner`, `GuideRetriever` | M2 (FSM), M3 (RAG) |
| `learning` | траектории, self-critique, индекс опыта | `TrajectoryStore`, `SelfCritic`, `ExperienceIndex` | M2, M3, M4 |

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

- **M1**: `AdbClient` (subprocess), `ScreenCapturer` (screencap/minicap),
  `OcrEngine` (PaddleOCR → Tesseract), `ElementDetector` (шаблоны OpenCV),
  обучаемый `StateClassifier` (≥5 состояний из `game.states`).
- **M2**: `InputDriver` + `Jitter`, `RewardDetector`, `OfferExecutor` (FSM),
  `TrajectoryStore` (JSONL), recovery-логика (перезапуск, таймауты).
- **M3**: скрапер гайдов → векторная БД, `GuideRetriever`, `Planner` (LLM),
  `SelfCritic` → `docs/reports/`.
- **M4**: `ExperienceIndex`, imitation learning, дообучение классификатора,
  метрика success rate «до/после».
