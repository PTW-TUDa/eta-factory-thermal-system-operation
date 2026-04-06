from __future__ import annotations

import json
import logging
import os
import pathlib
import sys

from eta_ctrl.core import EtaCtrl

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
ROOT_PATH = pathlib.Path(__file__).parent
CONFIG_RELPATH = "config/"
CONFIG_NAME = "eta_hnht_only_mas"
MAS_AGENTS_CONFIG_FILENAME = "eta_hnht_only_mas_agents.json"
MAS_EXPECT_MODE = "sim"
SERIES_NAME = "sim_benchmark_mas_mode"
RUN_NAME = "experiment_1"


def _apply_mas_controller_env(root_path: pathlib.Path) -> None:
    os.environ["MAS_AGENTS_CONFIG_PATH"] = str(root_path / "controller" / MAS_AGENTS_CONFIG_FILENAME)
    os.environ["MAS_EXPECT_MODE"] = MAS_EXPECT_MODE


def _ensure_package_on_sys_path(root_path: pathlib.Path) -> None:
    if str(root_path) not in sys.path:
        sys.path.insert(0, str(root_path))


def _ensure_default_bidding_log_path(root_path: pathlib.Path) -> None:
    if os.environ.get("MAS_BIDDING_LOG_PATH"):
        return
    bidding_dir = root_path / "results" / SERIES_NAME
    bidding_dir.mkdir(parents=True, exist_ok=True)
    path = bidding_dir / f"{RUN_NAME}_bidding_log.csv"
    os.environ["MAS_BIDDING_LOG_PATH"] = str(path)
    logger.info("Bidding log: %s", path)


def _scenario_csv_path(root_path: pathlib.Path, config_name: str) -> pathlib.Path:
    config_path = root_path / CONFIG_RELPATH / f"{config_name}.json"
    with config_path.open(encoding="utf-8") as f:
        cfg = json.load(f)
    rel = cfg["paths"]["scenarios_relpath"]
    name = cfg["environment_specific"]["scenario_files"][0]["path"]
    return (root_path / rel / name).resolve()


def _assert_scenario_csv_present(root_path: pathlib.Path, config_name: str) -> None:
    scenario_csv = _scenario_csv_path(root_path, config_name)
    if scenario_csv.is_file():
        return
    raise FileNotFoundError(
        f"Scenario data file not found: {scenario_csv}\n"
        "Obtain ETAFactory_HNHT_ScenarioData.csv (see README.md, section "
        "'Get Historical Scenario Data') and place it under "
        "eta_hnht_only/data/."
    )


def main() -> None:
    _apply_mas_controller_env(ROOT_PATH)
    _ensure_package_on_sys_path(ROOT_PATH)
    _ensure_default_bidding_log_path(ROOT_PATH)
    _assert_scenario_csv_present(ROOT_PATH, CONFIG_NAME)

    config_overwrite = {
        "settings": {
            "scenario_time_begin": "2025-09-26 00:00",
            "scenario_time_end": "2025-12-01 00:00",
            "use_random_time_slice": False,
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 30,  # 30 days
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 1,
        },
        "environment_specific": {
            "consider_algorithm_permission": False,
            "buffer_storage_upper_init_range": [60, 60],
            "buffer_storage_mid_init_range": [50, 50],
            "buffer_storage_lower_init_range": [45, 45],
            "vsi_storage_upper_init_range": [65, 65],
            "vsi_storage_mid_init_range": [55, 55],
            "vsi_storage_lower_init_range": [45, 55],
        },
    }

    experiment = EtaCtrl(
        root_path=ROOT_PATH,
        config_name=CONFIG_NAME,
        config_overwrite=config_overwrite,
        config_relpath=CONFIG_RELPATH,
    )
    experiment.play(series_name=SERIES_NAME, run_name=RUN_NAME)


if __name__ == "__main__":
    main()
