from __future__ import annotations

import logging
import os
import pathlib
import sys

from eta_ctrl.core import EtaCtrl

logger = logging.getLogger(__name__)

ROOT_PATH = pathlib.Path(__file__).parent
CONFIG_RELPATH = "config/"
CONFIG_NAME = "eta_hnht_only_mas_live"
MAS_AGENTS_CONFIG_FILENAME = "eta_hnht_only_mas_agents_live.json"
MAS_EXPECT_MODE = "live"
SERIES_NAME = "eta_hnht_only_live_mas"
RUN_NAME = "experiment_1"


def _apply_mas_controller_env(root_path: pathlib.Path) -> None:
    os.environ["MAS_AGENTS_CONFIG_PATH"] = str(root_path / "controller" / MAS_AGENTS_CONFIG_FILENAME)
    os.environ["MAS_EXPECT_MODE"] = MAS_EXPECT_MODE


def _ensure_package_on_sys_path(root_path: pathlib.Path) -> None:
    if str(root_path) not in sys.path:
        sys.path.insert(0, str(root_path))


def _ensure_default_bidding_log_path(root_path: pathlib.Path) -> None:
    # MASController writes per-clearing CSV only when MAS_BIDDING_LOG_PATH is set (see mas_controller.py).
    if os.environ.get("MAS_BIDDING_LOG_PATH"):
        return
    bidding_dir = root_path / "results" / SERIES_NAME
    bidding_dir.mkdir(parents=True, exist_ok=True)
    path = bidding_dir / f"{RUN_NAME}_bidding_log.csv"
    os.environ["MAS_BIDDING_LOG_PATH"] = str(path)
    logger.info("Bidding log: %s", path)


def main() -> None:
    _apply_mas_controller_env(ROOT_PATH)
    _ensure_package_on_sys_path(ROOT_PATH)
    _ensure_default_bidding_log_path(ROOT_PATH)

    experiment = EtaCtrl(
        root_path=ROOT_PATH,
        config_name=CONFIG_NAME,
        config_relpath=CONFIG_RELPATH,
    )
    experiment.play(series_name=SERIES_NAME, run_name=RUN_NAME)


if __name__ == "__main__":
    main()
