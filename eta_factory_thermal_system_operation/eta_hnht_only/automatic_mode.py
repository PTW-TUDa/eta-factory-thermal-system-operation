from __future__ import annotations

import pathlib

from eta_utility import get_logger
from eta_utility.eta_x import ETAx

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    get_logger()
    root_path = pathlib.Path(__file__).parent

    config_experiment_1_learn = {
        "settings": {
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 3,
            "sampling_time": 60,  # 1 min
            "plot_interval": 1,
        },
        "environment_specific": {
            "statevar_scenario": [
                "eta_factory_thermal_system_operation/eta_hnht_only/environment/state_variables/StateVar_AutomaticMode.csv"
            ],
            "scenario_time_begin": "2024-11-12 01:00",  # start from 2024-08-07 01:00
            "scenario_time_end": "2024-12-25 00:00",
            "random_sampling": False,
        },
    }

    experiment_1 = ETAx(
        root_path=root_path,
        config_name="eta_hnht_only_rulebased",
        config_overwrite=config_experiment_1_learn,
        relpath_config="config/",
    )

    experiment_1.play("automatic_mode_3days_adjusted_fmu_params", "experiment_1")


if __name__ == "__main__":
    main()
