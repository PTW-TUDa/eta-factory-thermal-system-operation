from __future__ import annotations

import pathlib

from eta_ctrl.core import EtaCtrl
from eta_ctrl.util import log_add_filehandler

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24

# Aligned with ppo_sweep.config_experiment_1_play
CONFIG_EXPERIMENT_PLAY = {
    "paths": {
        "scenarios_relpath": "../..",
    },
    "settings": {
        "scenario_time_begin": "2025-09-01 01:00",
        "scenario_time_end": "2025-12-01 00:00",
        "use_random_time_slice": False,
        "n_environments": 1,
        "n_episodes_play": 1,
        "episode_duration": SECONDS_PER_DAY * 90,  # 90 days
        "sampling_time": 60 * 3,  # 3 min
        "plot_interval": 1,
    },
    "environment_specific": {
        "save_wandb_summary_on_render": True,
        "consider_algorithm_permission": False,
        "buffer_storage_upper_init_range": [60, 60],
        "buffer_storage_mid_init_range": [50, 50],
        "buffer_storage_lower_init_range": [45, 45],
        "vsi_storage_upper_init_range": [65, 65],
        "vsi_storage_mid_init_range": [55, 55],
        "vsi_storage_lower_init_range": [45, 55],
    },
}

logger = log_add_filehandler(filename="test.log", level=1)


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    experiment = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_rulebased",
        config_overwrite=CONFIG_EXPERIMENT_PLAY,
        config_relpath="config/",
    )

    experiment.play(series_name="automatic_mode", run_name="experiment_1")


if __name__ == "__main__":
    main()
