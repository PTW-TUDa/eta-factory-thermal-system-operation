import json
import pathlib
from datetime import datetime
from pathlib import Path

import pandas as pd


def get_experiment_config_from_live_experiment(
    root_path: pathlib.Path,
    result_folder: str,
    scenario_name_for_sim: str = "experiment_1_000-01_episode_real2sim_UTC.csv",
    scenario_name_for_plotter: str = "experiment_1_000-01_episode.csv",
    config_name: str = "experiment_1_info.json",
) -> dict:
    """
    This function can be used to define a config for a sim experiment, based on a live experiment.

    returns: config in json format

    """

    config_path = root_path / "results" / result_folder / config_name
    scenario_path = root_path / "results" / result_folder / scenario_name_for_sim

    with Path.open(config_path) as f:
        live_config = json.load(f)

    experiment_scenario = pd.read_csv(
        scenario_path,
        sep=";",
        decimal=",",
    )
    # add tzinfo
    dt_start = datetime.strptime(experiment_scenario["time"].iloc[1], "%Y-%m-%d %H:%M:%S")  # noqa: DTZ007
    dt_end = datetime.strptime(experiment_scenario["time"].iloc[-1], "%Y-%m-%d %H:%M:%S")  # noqa: DTZ007

    # get full minutes for ETACtrl
    dt_start = dt_start.replace(second=0)
    dt_end = dt_end.replace(second=0)

    buffer_init_temp_upper = experiment_scenario["buffer_storage_upper_temperature"].iloc[0]
    buffer_init_temp_mid = experiment_scenario["buffer_storage_mid_temperature"].iloc[0]
    buffer_init_temp_lower = experiment_scenario["buffer_storage_lower_temperature"].iloc[0]

    vsi_init_temp_upper = experiment_scenario["vsi_storage_upper_temperature"].iloc[0]
    vsi_init_temp_mid = experiment_scenario["vsi_storage_mid_temperature"].iloc[0]
    vsi_init_temp_lower = experiment_scenario["vsi_storage_lower_temperature"].iloc[0]

    episode_duration = (dt_end - dt_start).total_seconds()
    sampling_time = live_config["settings"]["sampling_time"]

    return {
        "settings": {
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": episode_duration - sampling_time,
            "sampling_time": sampling_time,
            "plot_interval": 1,
            "scenario_time_begin": dt_start,
            "scenario_time_end": dt_end,
            "environment": {
                "random_sampling": False,
                "real_scenario_path": root_path / "results" / result_folder / scenario_name_for_plotter,
                "buffer_storage_upper_init_range": [buffer_init_temp_upper, buffer_init_temp_upper],
                "buffer_storage_mid_init_range": [buffer_init_temp_mid, buffer_init_temp_mid],
                "buffer_storage_lower_init_range": [buffer_init_temp_lower, buffer_init_temp_lower],
                "vsi_storage_upper_init_range": [vsi_init_temp_upper, vsi_init_temp_upper],
                "vsi_storage_mid_init_range": [vsi_init_temp_mid, vsi_init_temp_mid],
                "vsi_storage_lower_init_range": [vsi_init_temp_lower, vsi_init_temp_lower],
            },
            "scenario_files": [
                {
                    "path": str(scenario_path),
                    "time_conversion_str": "%Y-%m-%d %H:%M:%S",
                    "interpolation_method": "ffill",
                }
            ],
        },
    }
