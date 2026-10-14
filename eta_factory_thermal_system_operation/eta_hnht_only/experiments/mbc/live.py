from __future__ import annotations

import logging
import os
import pathlib
import sys

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import load_evaluation_scenario
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.live_utils.live_safety import live_system_confirmation

logger = logging.getLogger(__name__)

ROOT_PATH = HNHT_ROOT
CONFIG_RELPATH = "experiments/mbc"
CONFIG_NAME = "config_live"
MBC_AGENTS_CONFIG_FILENAME = "eta_hnht_only_mbc_agents_live.json"
MBC_EXPECT_MODE = "live"
SERIES_NAME = "eta_hnht_only_live_mbc"
RUN_NAME = "experiment_1"


def _apply_mbc_controller_env(root_path: pathlib.Path) -> None:
    os.environ["MBC_AGENTS_CONFIG_PATH"] = str(root_path / "controller" / MBC_AGENTS_CONFIG_FILENAME)
    os.environ["MBC_EXPECT_MODE"] = MBC_EXPECT_MODE


def _ensure_package_on_sys_path(root_path: pathlib.Path) -> None:
    if str(root_path) not in sys.path:
        sys.path.insert(0, str(root_path))


def _ensure_default_bidding_log_path(root_path: pathlib.Path) -> None:
    # MBCController writes per-clearing CSV only when MBC_BIDDING_LOG_PATH is set (see mbc_controller.py).
    if os.environ.get("MBC_BIDDING_LOG_PATH"):
        return
    bidding_dir = root_path / "results" / SERIES_NAME
    bidding_dir.mkdir(parents=True, exist_ok=True)
    path = bidding_dir / f"{RUN_NAME}_bidding_log.csv"
    os.environ["MBC_BIDDING_LOG_PATH"] = str(path)
    logger.info("Bidding log: %s", path)


def main() -> None:
    config_overwrite = load_evaluation_scenario("classic_3_day_live").config_overwrite()
    with live_system_confirmation():
        _apply_mbc_controller_env(ROOT_PATH)
        _ensure_package_on_sys_path(ROOT_PATH)
        _ensure_default_bidding_log_path(ROOT_PATH)

        experiment = EtaCtrl(
            root_path=ROOT_PATH,
            config_name=CONFIG_NAME,
            config_relpath=CONFIG_RELPATH,
            config_overwrite=config_overwrite,
        )
        experiment.play(series_name=SERIES_NAME, run_name=RUN_NAME)


if __name__ == "__main__":
    main()
