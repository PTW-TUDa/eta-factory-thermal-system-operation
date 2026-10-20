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
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.boiler_dispatch import (
    BOILER_DISPATCH_MODES,
    BOILER_OBSERVATIONS,
    BOILER_RETURN_K,
    BOILER_VOLUME_FLOW_M3_S,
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
    parser.add_argument("--boiler-dispatch-mode", choices=BOILER_DISPATCH_MODES, default="fixed_temperature")
    parser.add_argument(
        "--boiler-diagnostics", action="store_true", help="Read simulation-only Boiler SI/selector signals."
    )
    return parser.parse_args()


@contextmanager
def forecast_environment(
    configured: dict,
    provider: str,
    log_path: Path,
    *,
    boiler_diagnostics: bool = False,
    scenario_data_dir: Path | None = None,
    force_agents_config: bool = False,
) -> Iterator[Path | None]:
    keys = ("MBC_AGENTS_CONFIG_PATH", "MBC_SCENARIO_DATA_DIR", "MBC_EXPECT_MODE", "MBC_BIDDING_LOG_PATH")
    previous = {key: os.environ.get(key) for key in keys}
    # ETA-Ctrl requires a state file below its root when serializing Config provenance.
    with TemporaryDirectory(
        prefix=".eftso-coupled-forecast-", dir=HEATING_NETWORKS_ROOT if boiler_diagnostics else None
    ) as directory:
        config_path = MBC_AGENTS_CONFIG_PATH
        if provider != "current" or force_agents_config:
            config_path = Path(directory) / "agents.json"
            config_path.write_text(json.dumps(configured), encoding="utf-8")
        state_path = None
        if boiler_diagnostics:
            state_path = Path(directory) / "state_variables.csv"
            states = pd.read_csv(
                HEATING_NETWORKS_ROOT / "experiments/mbc/state_variables.csv", sep=";", dtype=str, keep_default_na=False
            )
            extra = []
            for name, ext_id in BOILER_OBSERVATIONS.items():
                row = dict.fromkeys(states.columns, "")
                row.update(
                    name=name,
                    ext_id=ext_id,
                    is_ext_output="True",
                    is_agent_observation="True" if name in (BOILER_RETURN_K, BOILER_VOLUME_FLOW_M3_S) else "",
                )
                extra.append(row)
            pd.concat([states, pd.DataFrame(extra)], ignore_index=True).to_csv(state_path, sep=";", index=False)
        try:
            os.environ.update(
                {
                    "MBC_AGENTS_CONFIG_PATH": str(config_path),
                    "MBC_SCENARIO_DATA_DIR": str(scenario_data_dir or HEATING_NETWORKS_ROOT / "data"),
                    "MBC_EXPECT_MODE": "sim",
                    "MBC_BIDDING_LOG_PATH": previous["MBC_BIDDING_LOG_PATH"] or str(log_path),
                }
            )
            yield state_path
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
    dispatch_path = log_path.parent / f"{args.run_name}_boiler_dispatch.csv"
    if (
        (previous_log_path and Path(previous_log_path).exists())
        or (not previous_log_path and log_path.exists())
        or episode_path.exists()
        or dispatch_path.exists()
    ):
        raise FileExistsError("Result artifact already exists; choose a fresh series/run name or log path.")
    diagnostic = args.boiler_diagnostics or args.boiler_dispatch_mode == "quantity_temperature"
    with forecast_environment(
        configured, args.forecast_provider, log_path, boiler_diagnostics=diagnostic
    ) as state_path:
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
                    "agent": {"boiler_dispatch_mode": args.boiler_dispatch_mode, "boiler_diagnostics": diagnostic},
                }
            }
            if args.results_subdir:
                overwrite["paths"] = {"results_relpath": output_root.relative_to(HEATING_NETWORKS_ROOT).as_posix()}
            if state_path is not None:
                overwrite.setdefault("paths", {})["state_file_relpath"] = str(state_path)
            experiment = EtaCtrl(
                root_path=HEATING_NETWORKS_ROOT,
                config_name="config",
                config_relpath="experiments/mbc",
                config_overwrite=overwrite,
            )
            experiment.play(series_name=args.series_name, run_name=args.run_name)
            experiment.model.log_terminal_interval(pd.read_csv(episode_path, sep=";", decimal=","))
            if diagnostic:
                pd.DataFrame(experiment.model.boiler_dispatch_records).to_csv(dispatch_path, index=False)
        finally:
            model = getattr(experiment, "_model", None)
            if model is not None:
                model.close_bidding_log()


if __name__ == "__main__":
    main()
