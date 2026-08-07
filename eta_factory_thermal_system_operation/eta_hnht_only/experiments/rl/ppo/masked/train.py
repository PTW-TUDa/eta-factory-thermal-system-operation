from __future__ import annotations

from eta_factory_thermal_system_operation.drl_utils.action_masks import MaskableEtaCtrl
from eta_factory_thermal_system_operation.drl_utils.wandb_functions import EtaCtrlWandbCallback
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    ##################
    #                #
    #    TRAINING    #
    #                #
    ##################

    config = {
        "setup": {},
        "settings": {},
        "environment_specific": {},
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
