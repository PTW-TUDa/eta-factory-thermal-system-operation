from __future__ import annotations

import pathlib

from eta_utility import get_logger
from eta_utility.eta_x import ETAx
from eta_utility.eta_x.common import LinearSchedule

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    get_logger()
    root_path = pathlib.Path(__file__).parent

    ##################
    #                #
    #    TRAINING    #
    #                #
    ##################

    config_experiment_1_learn = {
        "settings": {
            "n_environments": 16,
            "n_episodes_learn": 1000,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 7,  # 7 days,
            "sampling_time": 60 * 5,  # 5 min
            "plot_interval": 100,
        },
        "agent_specific": {
            "learning_rate": LinearSchedule(0.0002, 0.00002).value,
            "device": "cuda",  # "cuda" on systems with cuda installed
        },
    }

    experiment_1 = ETAx(
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config_experiment_1_learn,
        relpath_config="config/",
    )

    experiment_1.learn("PPO_baseline_experiment", "experiment_1")

    ##################
    #                #
    #   EXECUTING    #
    #                #
    ##################

    # experiment_1.play("PPO_baseline_experiment", "experiment_1")  # noqa: ERA001


if __name__ == "__main__":
    main()
