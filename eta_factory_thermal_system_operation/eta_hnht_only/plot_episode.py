import json
from datetime import datetime
from pathlib import Path

import pandas as pd
from common.render import Plotter

"""
This script is used to plot a live or sim episode with the Plotter.
"""

episode_df = pd.read_csv(
    "eta_factory_thermal_system_operation/eta_hnht_only/results/eta_hnht_only_live_20250731/experiment_1_000-01_episode.csv",
    sep=";",
    decimal=",",
    index_col=0,
)

config_path = (
    "eta_factory_thermal_system_operation/eta_hnht_only/results/eta_hnht_only_live_20250731/experiment_1_info.json"
)
with Path.open(config_path) as f:
    live_config = json.load(f)

plotter = Plotter(
    path_results="eta_factory_thermal_system_operation/eta_hnht_only/results/eta_hnht_only_live_20250731",
    file_name="experiment_1_000-01_episode.png",
    episode_df=episode_df,
    sampling_time=live_config["settings"]["sampling_time"],
    episode_duration=live_config["settings"]["episode_duration"],
    episode_datetime_begin=datetime.strptime(episode_df["time"].iloc[0], "%Y-%m-%d %H:%M:%S"),  # noqa: DTZ007
)

plotter.render_hnht_only_live_episode()
