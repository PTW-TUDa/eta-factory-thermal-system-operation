import json
from pathlib import Path

import pandas as pd
from hnht_utils.evaluation import EpisodeEvaluator

"""
This script is used to evaluate an episode with the EpisodeEvaluator.
"""

episode_df = pd.read_csv(
    "eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_sim_automatic_mode_benchmark/experiment_1_000-01_episode.csv",
    sep=";",
    decimal=",",
    index_col=0,
)

config_path = (
    "eta_factory_thermal_system_operation/eta_hnht_only/results"
    "/EISKIG_sim_automatic_mode_benchmark/experiment_1_info.json"
)
with Path.open(config_path) as f:
    live_config = json.load(f)

evaluator = EpisodeEvaluator(
    path_results="eta_factory_thermal_system_operation/eta_hnht_only/results/EISKIG_sim_automatic_mode_benchmark",
    episode_df=episode_df,
    sampling_time=live_config["settings"]["sampling_time"],
    episode_duration=live_config["settings"]["episode_duration"],
)

evaluator.evaluate_hnht_only_episode(save_name="experiment_1_000-01_episode_evaluation.json")
