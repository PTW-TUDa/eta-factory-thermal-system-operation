from __future__ import annotations

import argparse
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.forecast_configuration import (
    PROVIDERS,
    SELECTED_AGENTS,
    provider_configuration,
)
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
    parser.add_argument("--results-subdir", default="", help="Simulation result subdirectory, not an ETA-Ctrl series.")
    parser.add_argument("--forecast-provider", choices=PROVIDERS, default="current")
    parser.add_argument("--forecast-agent", action="append", help="Selected consumer; repeat for multiple agents.")
    parser.add_argument("--ridge-model-dir", type=Path)
    return parser.parse_args()


@contextmanager
def forecast_environment(configured: dict, provider: str, log_path: Path) -> Iterator[None]:
    keys = ("MBC_AGENTS_CONFIG_PATH", "MBC_SCENARIO_DATA_DIR", "MBC_EXPECT_MODE", "MBC_BIDDING_LOG_PATH")
    previous = {key: os.environ.get(key) for key in keys}
    with TemporaryDirectory(prefix="eftso-coupled-forecast-") as directory:
        config_path = MBC_AGENTS_CONFIG_PATH
        if provider != "current":
            config_path = Path(directory) / "agents.json"
            config_path.write_text(json.dumps(configured), encoding="utf-8")
        try:
            os.environ.update(
                {
                    "MBC_AGENTS_CONFIG_PATH": str(config_path),
                    "MBC_SCENARIO_DATA_DIR": str(HEATING_NETWORKS_ROOT / "data"),
                    "MBC_EXPECT_MODE": "sim",
                    "MBC_BIDDING_LOG_PATH": previous["MBC_BIDDING_LOG_PATH"] or str(log_path),
                }
            )
            yield
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def main() -> None:
    args = parse_args()
    if args.duration_hours <= 0:
        raise ValueError("duration-hours must be positive")

    selected = tuple(args.forecast_agent or SELECTED_AGENTS)
    original = json.loads(MBC_AGENTS_CONFIG_PATH.read_text(encoding="utf-8"))
    configured = provider_configuration(
        original,
        args.forecast_provider,
        selected,
        args.ridge_model_dir,
        args.scenario_start,
    )
    results = (HEATING_NETWORKS_ROOT / "results").resolve()
    output_root = (results / args.results_subdir).resolve()
    if not output_root.is_relative_to(results):
        raise ValueError("Result subdirectory must stay inside heating-network results")
    log_path = output_root / args.series_name / f"{args.run_name}_bidding_log.csv"
    previous_log_path = os.environ.get("MBC_BIDDING_LOG_PATH")
    episode_path = log_path.parent / f"{args.run_name}_000-01_episode.csv"
    if (
        (previous_log_path and Path(previous_log_path).exists())
        or (not previous_log_path and log_path.exists())
        or episode_path.exists()
    ):
        raise FileExistsError("Result artifact already exists; choose a fresh series/run name or log path.")
    with forecast_environment(configured, args.forecast_provider, log_path):
        experiment = None
        try:
            overwrite = {
                "settings": {
                    "scenario_time_begin": args.scenario_start,
                    "scenario_time_end": args.scenario_end,
                    "episode_duration": args.duration_hours * SECONDS_PER_HOUR,
                    "use_random_time_slice": False,
                    "n_environments": 1,
                    "n_episodes_play": 1,
                }
            }
            if args.results_subdir:
                overwrite["paths"] = {"results_relpath": output_root.relative_to(HEATING_NETWORKS_ROOT).as_posix()}
            experiment = EtaCtrl(
                root_path=HEATING_NETWORKS_ROOT,
                config_name="config",
                config_relpath="experiments/mbc",
                config_overwrite=overwrite,
            )
            experiment.play(series_name=args.series_name, run_name=args.run_name)
            experiment.model.log_terminal_interval(pd.read_csv(episode_path, sep=";", decimal=","))
        finally:
            model = getattr(experiment, "_model", None)
            if model is not None:
                model.close_bidding_log()


if __name__ == "__main__":
    main()
