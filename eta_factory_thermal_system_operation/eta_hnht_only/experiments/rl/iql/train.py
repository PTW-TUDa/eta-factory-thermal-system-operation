from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import wandb

from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import IQLWandbLogger
from eta_factory_thermal_system_operation.agents.offline_rl.iql.training import save_model, train_iql
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.iql_checkpoint import (
    EVALUATION_PREFIXES,
    evaluate_iql_checkpoint,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.paths import WANDB_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput

DATASET_PATH = IQL_ROOT / "data_sources" / "real_world" / "data" / "04_eneffco_dataset.npz"
CHECKPOINT_PATH = HNHT_ROOT / "results" / "iql_training" / "model_real_world.pt"
N_STEPS = 150_000
LOG_INTERVAL = 100

# Best configuration found so far: sweep iql_sweep_v2, trial 012, checkpoint step_150000.
# Copied from that checkpoint's stored config; all three networks used the same architecture.
_BEST_NETWORK = {"hidden_dims": [200, 200, 200], "activations": ["silu"] * 3, "layer_norms": [False] * 3}
CONFIG_VALUES: dict[str, Any] = {
    "action_count": 81,
    "actor": _BEST_NETWORK,
    "critic": _BEST_NETWORK,
    "value": _BEST_NETWORK,
    "actor_learning_rate": 4.6592770795865906e-05,
    "critic_learning_rate": 0.00012821204021346244,
    "value_learning_rate": 6.405279810934984e-05,
    "batch_size": 128,
    "gamma": 0.999,
    "target_update_rate": 0.005,
    "expectile": 0.8,
    "temperature": 0.5043151333580984,
    "seed": 123,
    "device": "auto",
}


def evaluate_final_checkpoint(checkpoint_path: Path, *, run_id: str) -> dict[str, float]:
    """Evaluate the saved policy on the deterministic 14-day scenario."""
    return evaluate_iql_checkpoint(
        checkpoint_path,
        scenario_name="single_14_day",
        results_relpath="results/iql_training",
        run_name=f"model_real_world_{run_id}",
        output=EvaluationOutput(plots=False, episode_csv=True),
    )


def main() -> None:
    """Train IQL with the hard-coded configuration and evaluate the final checkpoint."""

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with wandb.init(
        project="iql_hnht_only",
        entity="ETA-Research-Factory",
        name="iql_real_world_training",
        tags=["iql", "offline_rl", "real_world_data"],
        job_type="iql-training",
        dir=str(WANDB_ROOT),
        config={**CONFIG_VALUES, "n_steps": N_STEPS, "log_interval": LOG_INTERVAL},
        save_code=True,
        reinit="finish_previous",
    ) as run:
        logger = IQLWandbLogger(run, evaluation_prefixes=EVALUATION_PREFIXES)
        trainer, history = train_iql(
            dataset_path=DATASET_PATH.resolve(),
            config_values=CONFIG_VALUES,
            n_steps=N_STEPS,
            log_interval=LOG_INTERVAL,
            callback=logger,
        )
        checkpoint_path = save_model(trainer, history, CHECKPOINT_PATH.resolve(), callback=logger)
        metrics = evaluate_final_checkpoint(checkpoint_path, run_id=run.id)
        logger.on_evaluation_end(metrics, step=trainer.step)


if __name__ == "__main__":
    main()
