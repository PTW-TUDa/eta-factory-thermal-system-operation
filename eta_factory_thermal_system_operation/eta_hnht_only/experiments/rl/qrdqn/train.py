from __future__ import annotations

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.wandb_functions import EtaCtrlWandbCallback


def main() -> None:
    config_overwrite = {
        "settings": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
            "agent": {
                "device": "cuda",
            },
        },
    }

    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_overwrite,
        config_relpath="experiments/rl/qrdqn",
    )

    series_name = "qrdqn_experiment"
    run_name = "experiment_1"

    wandb_callback = EtaCtrlWandbCallback(
        config=experiment.config,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        series_name=series_name,
        run_name=run_name,
        tags=["qrdqn", "off-policy", "test"],
    )

    experiment.learn(series_name=series_name, run_name=run_name, callbacks=wandb_callback)


if __name__ == "__main__":
    main()
