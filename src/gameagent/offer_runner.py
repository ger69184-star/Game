"""Сборка агента из конфига и запуск оффера: `gameagent run-offer --game <id>`."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TextIO

from gameagent.config import (
    DEFAULT_CONFIG_PATH,
    AppConfig,
    ConfigError,
    GameConfig,
    load_config,
)
from gameagent.control.input import AdbInputDriver, HumanizedInputDriver
from gameagent.control.interfaces import InputDriver
from gameagent.control.jitter import GaussianJitter
from gameagent.control.recovery import DeviceRecovery
from gameagent.control.reward import OcrRewardDetector
from gameagent.control.transport import build_adb_client
from gameagent.device import AdbClient, AdbError
from gameagent.humanizer import HumanizerConfig, HumanizerProxy, load_humanizer_config
from gameagent.learning.interfaces import TrajectoryStore
from gameagent.learning.storage import JsonlTrajectoryStore
from gameagent.logging_setup import get_logger, setup_logging
from gameagent.models import Action, OfferResult
from gameagent.perception.capture import AdbScreenCapturer
from gameagent.perception.classifier import (
    ClassificationError,
    RuleStateClassifier,
    SklearnStateClassifier,
)
from gameagent.perception.detection import DetectionError, TemplateElementDetector
from gameagent.perception.interfaces import ElementDetector, OcrEngine, StateClassifier
from gameagent.perception.ocr import OcrError, create_ocr_engine
from gameagent.planner.fsm import FsmOfferExecutor
from gameagent.planner.transfer import StateMapping, TransferPolicy

MODELS_DIR = Path("models")


class RunnerError(RuntimeError):
    """Ошибка сборки агента (нет игры, неполный конфиг, нет классификатора)."""


def game_config_path(game_id: str) -> Path:
    return Path("configs") / f"{game_id}.yaml"


def _build_classifier(cfg: GameConfig) -> StateClassifier:
    model_path = MODELS_DIR / f"{cfg.id}.joblib"
    if model_path.is_file():
        try:
            return SklearnStateClassifier.load(model_path)
        except ClassificationError:
            pass  # падаем на rule-based
    try:
        return RuleStateClassifier.from_game_config(cfg)
    except ClassificationError as exc:
        raise RunnerError(
            f"для игры '{cfg.id}' нет ни обученной модели ({model_path}), "
            f"ни state_keywords в конфиге: {exc}"
        ) from exc


def _build_detector(game_id: str) -> ElementDetector | None:
    templates = Path("configs") / game_id / "templates"
    if not templates.is_dir():
        return None
    try:
        return TemplateElementDetector(templates)
    except DetectionError as exc:
        raise RunnerError(str(exc)) from exc


def build_executor(
    cfg: AppConfig,
    *,
    adb: AdbClient | None = None,
    ocr: OcrEngine | None = None,
    store: TrajectoryStore | None = None,
    sleep: Callable[[float], None] | None = None,
    humanizer: HumanizerConfig | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> FsmOfferExecutor:
    """Собрать FSM-исполнителя; тесты подменяют adb/ocr/store/sleep/humanizer."""
    if cfg.game is None:
        raise RunnerError(
            "в конфиге нет секции game — создай configs/<game>.yaml "
            "(см. комментарий в configs/default.yaml)"
        )
    game = cfg.game
    policy: dict[str, Action] = {state: spec.to_action() for state, spec in game.policy.items()}
    if not policy:
        raise RunnerError(f"game.policy пуст — FSM нечего делать (игра {game.id})")

    # V4: источник клиента выбирается transport.type; сам агент не меняется.
    client = adb if adb is not None else build_adb_client(cfg)
    client.connect()
    sleep_fn = sleep if sleep is not None else time.sleep
    engine = ocr if ocr is not None else create_ocr_engine(cfg.ocr)
    jitter = GaussianJitter(
        tap_jitter_px=cfg.control.tap_jitter_px,
        delay_jitter_ratio=cfg.control.delay_jitter_ratio,
    )
    base_driver = AdbInputDriver(client, command_timeout_s=cfg.control.command_timeout_s)
    # V3: humanizer — прокси поверх control вместо M2-джиттера, если включён
    # (параметры — humanizer/config.yaml, стартовые/калибруемые).
    humanizer_cfg = humanizer if humanizer is not None else load_humanizer_config()
    if humanizer_cfg.enabled:
        driver: InputDriver = HumanizerProxy(base_driver, humanizer_cfg, sleep=sleep_fn)
    else:
        driver = HumanizedInputDriver(
            base_driver,
            jitter,
            sleep=sleep_fn,
            post_delay_s=cfg.control.post_tap_delay_s,
        )
    recovery = DeviceRecovery(
        client,
        restart_command=cfg.emulator.restart_command,
        restart_timeout_s=cfg.emulator.restart_timeout_s,
        ready_timeout_s=cfg.emulator.ready_timeout_s,
    )
    trajectory_store = store if store is not None else JsonlTrajectoryStore()
    return FsmOfferExecutor(
        capturer=AdbScreenCapturer(client),
        ocr=engine,
        classifier=_build_classifier(game),
        driver=driver,
        policy=policy,
        reward_detector=OcrRewardDetector(game.reward_keywords),
        detector=_build_detector(game.id),
        recovery=recovery,
        store=trajectory_store,
        game_id=game.id,
        swipe_duration_ms=cfg.control.swipe_duration_ms,
        reward_config=cfg.reward,
        transfer=_build_transfer(cfg),
        max_stall_steps=cfg.control.max_stall_steps,
        stall_handler=_build_stall_handler(cfg, adb),
        should_stop=should_stop,
        sleep=sleep_fn,
    )


def _build_stall_handler(
    cfg: AppConfig, adb: AdbClient | None
) -> Callable[[str, str], bool] | None:
    """V2.3: рестарт игры при застревании; без пакета/adb — None (→ recovery)."""
    if adb is None or cfg.game is None or not cfg.game.package:
        return None
    restart = _restart_game(adb, cfg.game.package)

    def handler(state_name: str, escalation: str) -> bool:
        del state_name, escalation
        return restart()

    return handler


def _build_transfer(cfg: AppConfig) -> TransferPolicy | None:
    """V2.2: универсальная политика + маппинг состояний игры (если есть)."""
    if not cfg.transfer.enabled or cfg.game is None:
        return None
    mapping_path = cfg.transfer.state_mapping_path or StateMapping.default_path(cfg.game.id)
    mapping = None
    if mapping_path.is_file():
        mapping = StateMapping.load(mapping_path)
    return TransferPolicy(cfg.transfer, mapping)


def _restart_game(adb: AdbClient, package: str) -> Callable[[], bool]:
    """Хук self-healing (V2.3): перезапуск игры через monkey-интент."""
    log = get_logger("runner")

    def handler() -> bool:
        try:
            adb.shell(
                [
                    "monkey",
                    "-p",
                    package,
                    "-c",
                    "android.intent.category.LAUNCHER",
                    "1",
                ],
                timeout_s=30.0,
            )
        except AdbError as exc:
            log.warning("restart_game_failed", package=package, error=str(exc))
            return False
        log.info("restart_game", package=package)
        return True

    return handler


def run_offer(
    cfg: AppConfig,
    *,
    max_steps: int,
    step_timeout_s: float,
    adb: AdbClient | None = None,
    ocr: OcrEngine | None = None,
    store: TrajectoryStore | None = None,
    sleep: Callable[[float], None] | None = None,
    stdout: TextIO = sys.stdout,
) -> int:
    executor = build_executor(cfg, adb=adb, ocr=ocr, store=store, sleep=sleep)
    goal = cfg.game.offer_goal if cfg.game else ""
    result: OfferResult = executor.run(
        goal,
        max_steps=max_steps,
        step_timeout_s=step_timeout_s,
    )
    json.dump(
        {
            "success": result.success,
            "steps": result.steps,
            "final_state": result.final_state,
            "reason": result.reason,
        },
        stdout,
        ensure_ascii=False,
    )
    stdout.write("\n")
    return 0 if result.success else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gameagent",
        description="Автономный агент прохождения офферов.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser(
        "run-offer",
        help="пройти оффер игры с помощью FSM-агента",
    )
    run_parser.add_argument("--game", required=True, help="id игры (configs/<id>.yaml)")
    run_parser.add_argument("--max-steps", type=int, default=200)
    run_parser.add_argument("--step-timeout", type=float, default=60.0)
    run_parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="базовый конфиг поверх него кладётся configs/<game>.yaml",
    )
    serve_parser = subparsers.add_parser(
        "serve",
        help="HTTP-сервер агента: /health /status /run /stop /logs (V5, Termux)",
    )
    serve_parser.add_argument("--host", default="0.0.0.0")
    serve_parser.add_argument("--port", type=int, default=8080)
    serve_parser.add_argument(
        "--token",
        default=None,
        help="Bearer-токен; по умолчанию env GAMEAGENT_SERVER_TOKEN",
    )
    args = parser.parse_args(argv)

    if args.command == "serve":
        from gameagent.server import AgentServer

        server = AgentServer(host=args.host, port=args.port, token=args.token)
        logger = get_logger("runner")
        logger.info(
            "serve_start",
            url=server.url,
            auth=bool(args.token or os.environ.get("GAMEAGENT_SERVER_TOKEN")),
        )
        print(f"Слушаю {server.url}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nостановлено.")
        return 0

    if args.command == "run-offer":
        game_path = game_config_path(args.game)
        try:
            cfg = load_config(game_path, base=args.config)
        except ConfigError as exc:
            print(exc, file=sys.stderr)
            return 2
        setup_logging(cfg.logging)
        logger = get_logger("runner")
        logger.info("run_offer_start", game=args.game, max_steps=args.max_steps)
        try:
            return run_offer(
                cfg,
                max_steps=args.max_steps,
                step_timeout_s=args.step_timeout,
            )
        except (RunnerError, AdbError, OcrError) as exc:
            logger.error("run_offer_failed", error=str(exc))
            print(f"Ошибка запуска: {exc}", file=sys.stderr)
            return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
