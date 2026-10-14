from __future__ import annotations

import torch as th
from eta_ctrl.common import LinearSchedule

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.action_masks import MaskableEtaCtrl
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
            "agent": {
            "learning_rate": LinearSchedule(0.0004, 0.00002).value,
            "policy_kwargs": {"activation_fn": th.nn.ReLU}
            }
        },
    }

    experiment_1 = MaskableEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config,
        config_relpath="experiments/rl/ppo/masked",
    )

    series_name = "ppo_mask"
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
