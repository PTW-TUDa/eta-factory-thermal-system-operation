from __future__ import annotations

import pathlib

from eta_ctrl.core import EtaCtrl
from eta_ctrl.util import log_add_filehandler

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24

logger = log_add_filehandler(filename="test.log", level=1)


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    config_experiment = {
        "settings": {
            "n_environments": 1,
            "n_episodes_play": 5,
            "episode_duration": SECONDS_PER_DAY * 1,
            "sampling_time": 180,  # 3 min
            "plot_interval": 1,
            "use_random_time_slice": True,
            "scenario_time_begin": "2024-11-01 00:00",
            "scenario_time_end": "2025-01-30 00:00",
        },
        "environment_specific": {},
    }

    experiment = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_rulebased",
        config_overwrite=config_experiment,
        config_relpath="config/",
    )

    experiment.play(series_name="automatic_mode", run_name="experiment_1")


if __name__ == "__main__":
    main()
