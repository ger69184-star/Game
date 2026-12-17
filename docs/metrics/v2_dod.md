# DoD V2: baseline M4 → v2 (6 метрик)

Таблица закрывает веху V2 только **после** заполнения всех строк реальными
данными (прогоны на эмуляторе, песочница данных не даёт). Как считать —
в колонке «источник»; `TODO(unknown)` — замерить на машине пользователя.

| # | Метрика | Baseline M4 | v2 | Источник |
|---|---|---|---|---|
| 1 | Сессии до первого стабильного прохода | TODO(unknown) | TODO(unknown) | `logs/trajectories/`: первые N сессий до success-серии; `curriculum.stats()` |
| 2 | Success rate за 10 сессий на новой игре | TODO(unknown) | TODO(unknown) | `python -m scripts.metrics_report --first-n 10` |
| 3 | Время до `completed` (медиана, с) | TODO(unknown) | TODO(unknown) | `finished_at - started_at` по успешным сессиям (parquet-архив) |
| 4 | Баги, найденные property-based (hypothesis) | TODO(unknown) | см. `tests/test_properties.py` | `GAMEAGENT_HYPOTHESIS_EXAMPLES=5000 uv run pytest tests/test_properties.py` (nightly); CI — 200 |
| 5 | Автоисправленные баги (self-healing) | — | TODO(unknown) | счёт событий `self_healing`/`self_healing_done` в `logs/gameagent.log` + `scripts/triage.py` |
| 6 | Время «падение → готовое репро» (мин) | TODO(unknown) | TODO(unknown) | `python -m scripts.triage --log ... --write-repro`; время от инцидента до создания `scripts/repro/<id>.py` |

Статус: **не закрыта** — колонки baseline/v2 заполняются реальными прогонами.
Веха V2.x по коду считается готовой (pytest зелёный), но DoD выполняется
на машине пользователя после установки первой игры (BlueStacks).
