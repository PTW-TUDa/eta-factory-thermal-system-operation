from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.action_masks import MaskableEtaCtrl
from eta_factory_thermal_system_operation.utils.rl_utils.wandb_functions import EtaCtrlWandbCallback

FRAME_STACK_SIZE = 4


def main() -> None:
    config_overwrite = {
        "setup": {
            "environment_import": (
                "eta_factory_thermal_system_operation.eta_hnht_only.environment.frame_stack."
                "FrameStackedHeatingNetworkHighTemperatureSim"
            ),
        },
        "paths": {
            "state_file_relpath": "experiments/rl/ppo/masked/state_variables_enriched.csv",
        },
        "settings": {
            "environment": {
                "frame_stack_size": FRAME_STACK_SIZE,
            },
        },
    }

    experiment = MaskableEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_overwrite,
        config_relpath="experiments/rl/ppo/masked",
    )

    series_name = f"ppo_mask_enriched_frame_stack_{FRAME_STACK_SIZE}"
    run_name = "experiment_1"

    wandb_callback = EtaCtrlWandbCallback(
        config=experiment.config,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        series_name=series_name,
        run_name=run_name,
        tags=["masked-ppo", "enriched-observations", "frame-stack"],
    )

    experiment.learn(series_name=series_name, run_name=run_name, callbacks=wandb_callback)


if __name__ == "__main__":
    main()
