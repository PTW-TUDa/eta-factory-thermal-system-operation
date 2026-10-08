from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd
from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_heating_networks.paths import (
    HEATING_NETWORKS_ROOT,
    MBC_AGENTS_CONFIG_PATH,
)

SECONDS_PER_HOUR = 3600


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the live=False HNHT/HNLT MBC baseline.")
    parser.add_argument("--scenario-start", default="2024-11-01 00:00")
    parser.add_argument("--scenario-end", default="2025-09-25 00:00")
    parser.add_argument("--duration-hours", type=float, default=24.0)
    parser.add_argument("--series-name", default="sim_mbc_hnht_hnlt")
    parser.add_argument("--run-name", default="baseline")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.duration_hours <= 0:
        raise ValueError("duration-hours must be positive")

    os.environ["MBC_AGENTS_CONFIG_PATH"] = str(MBC_AGENTS_CONFIG_PATH)
    os.environ["MBC_SCENARIO_DATA_DIR"] = str(HEATING_NETWORKS_ROOT / "data")
    os.environ["MBC_EXPECT_MODE"] = "sim"
    log_path = HEATING_NETWORKS_ROOT / "results" / args.series_name / f"{args.run_name}_bidding_log.csv"
    previous_log_path = os.environ.get("MBC_BIDDING_LOG_PATH")
    episode_path = log_path.parent / f"{args.run_name}_000-01_episode.csv"
    if (
        (previous_log_path and Path(previous_log_path).exists())
        or (not previous_log_path and log_path.exists())
        or episode_path.exists()
    ):
        raise FileExistsError("Result artifact already exists; choose a fresh series/run name or log path.")
    os.environ["MBC_BIDDING_LOG_PATH"] = previous_log_path or str(log_path)
    experiment = None
    try:
        experiment = EtaCtrl(
            root_path=HEATING_NETWORKS_ROOT,
            config_name="config",
            config_relpath="experiments/mbc",
            config_overwrite={
                "settings": {
                    "scenario_time_begin": args.scenario_start,
                    "scenario_time_end": args.scenario_end,
                    "episode_duration": args.duration_hours * SECONDS_PER_HOUR,
                    "use_random_time_slice": False,
                    "n_environments": 1,
                    "n_episodes_play": 1,
                }
            },
        )
        experiment.play(series_name=args.series_name, run_name=args.run_name)
        experiment.model.log_terminal_interval(pd.read_csv(episode_path, sep=";", decimal=","))
    finally:
        model = getattr(experiment, "_model", None)
        if model is not None:
            model.close_bidding_log()
        if previous_log_path is None:
            os.environ.pop("MBC_BIDDING_LOG_PATH", None)
        else:
            os.environ["MBC_BIDDING_LOG_PATH"] = previous_log_path


if __name__ == "__main__":
    main()
