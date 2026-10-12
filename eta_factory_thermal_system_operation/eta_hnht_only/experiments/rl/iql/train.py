from __future__ import annotations

import logging
from functools import partial
from pathlib import Path

from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import IQLWandbCallback
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLTrainer
from eta_factory_thermal_system_operation.agents.offline_rl.iql.training import run_training
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.iql_checkpoint import evaluate_iql_checkpoint
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.paths import WANDB_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput


def evaluate_final_checkpoint(trainer: IQLTrainer, *, checkpoint_path: Path, callback: IQLWandbCallback) -> None:
    """Evaluate the saved policy and log mean KPIs to its training run."""
    metrics = evaluate_iql_checkpoint(
        checkpoint_path,
        scenario_name="single_14_day",
        results_relpath="results/iql_training",
        run_name=f"model_real_world_{callback.wandb_run.id}",
        output=EvaluationOutput(plots=False, episode_csv=True),
    )
    callback.on_evaluation_end(metrics, step=trainer.step)


def main() -> None:
    """Train IQL and evaluate its final checkpoint in the HNHT simulation."""

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    checkpoint_path = (HNHT_ROOT / "results" / "iql_training" / "model_real_world.pt").resolve()
    callback = IQLWandbCallback(
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        run_name="iql_real_world_training",
        tags=["iql", "offline_rl", "real_world_data"],
        directory=WANDB_ROOT,
    )

    run_training(
        dataset_path=(IQL_ROOT / "data_sources" / "real_world" / "data" / "04_eneffco_dataset.npz").resolve(),
        checkpoint_path=checkpoint_path,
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
            "seed": 123,
            "device": "auto",
        },
        n_steps=50_000,
        log_interval=100,
        callback=callback,
        on_training_end=partial(
            evaluate_final_checkpoint,
            checkpoint_path=checkpoint_path,
            callback=callback,
        ),
    )


if __name__ == "__main__":
    main()
