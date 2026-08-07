import json
from pathlib import Path

import pandas as pd

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import EpisodeEvaluator
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.render import MetricRender, Plotter

"""
This script is used to evaluate an episode with the EpisodeEvaluator.
"""

RESULTS_DIR = Path("eta_factory_thermal_system_operation/eta_hnht_only/results/experiment")
EPISODE_FILE = RESULTS_DIR / "experiment_1_000-01_episode.csv"
CONFIG_FILE = RESULTS_DIR / "experiment_1_info.json"

EVALUATION_JSON_FILE = Path(f"{EPISODE_FILE.stem}_evaluation.json")
EVALUATION_PDF_FILE = Path(f"{EPISODE_FILE.stem}_evaluation.pdf")
EPISODE_PLOT_FILE = Path(f"{EPISODE_FILE.stem}.png")

episode_df = pd.read_csv(
    EPISODE_FILE,
    sep=";",
    decimal=",",
    index_col=0,
)

with Path.open(CONFIG_FILE) as f:
    live_config = json.load(f)

evaluator = EpisodeEvaluator(
    path_results=RESULTS_DIR,
    episode_df=episode_df,
    sampling_time=live_config["settings"]["sampling_time"],
    episode_duration=live_config["settings"]["episode_duration"],
)

episode_evaluation_dict = evaluator.evaluate_hnht_only_episode(save_name=EVALUATION_JSON_FILE)

metric_render = MetricRender(path_results=RESULTS_DIR)
metric_render.render_hnht_only_evaluation_metrics(
    save_name=EVALUATION_PDF_FILE, episode_evaluation_dict=episode_evaluation_dict
)

plotter = Plotter(
    path_results=RESULTS_DIR,
    episode_df=episode_df,
    sampling_time=live_config["settings"]["sampling_time"],
    episode_duration=live_config["settings"]["episode_duration"],
    episode_datetime_begin=pd.to_datetime(episode_df["time"].iloc[0]).to_pydatetime(),
)
plotter.render_hnht_only_live_episode(save_name=EPISODE_PLOT_FILE)
