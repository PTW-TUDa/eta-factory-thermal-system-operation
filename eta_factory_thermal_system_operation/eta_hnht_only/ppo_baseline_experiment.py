from __future__ import annotations

import pathlib

from eta_ctrl.common import LinearSchedule
from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.drl_utils.wandb_functions import EtaCtrlWandbCallback

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    ##################
    #                #
    #    TRAINING    #
    #                #
    ##################

    config = {
        "settings": {
            "n_environments": 16,
            "n_episodes_learn": 1000,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 7,  # 7 days,
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 100,
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
        },
        "environment_specific": {},
        "agent_specific": {
            "learning_rate": LinearSchedule(0.0002, 0.00002).value,
            "device": "cuda",  # "cuda" on systems with cuda installed
        },
    }

    experiment_1 = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config,
        config_relpath="config/",
    )

    series_name = "ppo_baseline_experiment"
    run_name = "experiment_1"

    wandbcallback = EtaCtrlWandbCallback(
        config=experiment_1.config,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        series_name=series_name,
        run_name=run_name,
        tags=["test"],
    )

    experiment_1.learn(series_name=series_name, run_name=run_name, callbacks=wandbcallback)

    ##################
    #                #
    #   EXECUTING    #
    #                #
    ##################

    experiment_1.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
