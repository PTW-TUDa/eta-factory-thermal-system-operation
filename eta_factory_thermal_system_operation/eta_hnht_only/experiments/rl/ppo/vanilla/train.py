from __future__ import annotations

from eta_ctrl.common import LinearSchedule
from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.wandb_functions import EtaCtrlWandbCallback

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    ##################
    #                #
    #    TRAINING    #
    #                #
    ##################

    config = {
        "settings": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
            "environment": {},
            "agent": {
                "learning_rate": LinearSchedule(0.0002, 0.00002).value,
                "device": "cuda",  # "cuda" on systems with cuda installed
            },
        },
    }

    experiment_1 = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config,
        config_relpath="experiments/rl/ppo/vanilla",
    )

    series_name = "ppo_vanilla_experiment"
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


if __name__ == "__main__":
    main()
