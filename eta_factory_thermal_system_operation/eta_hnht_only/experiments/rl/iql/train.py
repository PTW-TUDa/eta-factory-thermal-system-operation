from __future__ import annotations

import logging

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.paths import WANDB_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.iql.callbacks import IQLWandbCallback
from eta_factory_thermal_system_operation.utils.rl_utils.iql.training import run_training


def main() -> None:
    """Train IQL with W&B tracking on the prepared real-world dataset."""

    logging.basicConfig(level=logging.INFO, format="%(message)s")

    run_training(
        dataset_path=(IQL_ROOT / "data_sources" / "real_world" / "data" / "04_eneffco_dataset.npz").resolve(),
        checkpoint_path=(HNHT_ROOT / "results" / "iql_training" / "model_real_world.pt").resolve(),
        config_values={
            "hidden_dims": [512, 512],
            "actor_learning_rate": 0.000143,
            "critic_learning_rate": 0.000131,
            "value_learning_rate": 0.000816,
            "batch_size": 512,
            "gamma": 0.997,
            "target_update_rate": 0.001,
            "expectile": 0.9,
            "temperature": 5.1,
            "max_grad_norm": 10.0,
            "seed": 123,
            "device": "auto",
        },
        n_steps=50_000,
        log_interval=100,
        callback=IQLWandbCallback(
            project="eta_hnht_only",
            entity="ETA-Research-Factory",
            run_name="iql_real_world_training",
            tags=["iql", "offline_rl", "real_world_data"],
            directory=WANDB_ROOT,
        ),
    )


if __name__ == "__main__":
    main()
