from __future__ import annotations

import json
import logging
import platform
from collections.abc import Mapping
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.drl_utils.iql.callbacks import (
    IQLRunMetadata,
    IQLTrainingCallback,
    IQLWandbCallback,
)
from eta_factory_thermal_system_operation.drl_utils.iql.dataset import (
    OfflineDataset,
    dataset_sha256,
    fit_normalization,
)
from eta_factory_thermal_system_operation.drl_utils.iql.trainer import IQLTrainer
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.paths import WANDB_ROOT

logger = logging.getLogger(__name__)
IQL_ROOT = HNHT_ROOT / "experiments" / "rl" / "iql"


def load_config(path: Path) -> dict[str, Any]:
    """Load the complete IQL experiment configuration.

    Args:
        path: IQL experiment JSON configuration.

    Returns:
        Parsed configuration containing environment, algorithm, and offline
        training settings.
    """

    return json.loads(Path(path).read_text(encoding="utf-8"))


def train_iql(
    *,
    dataset_path: Path,
    checkpoint_path: Path,
    config_values: Mapping[str, Any],
    n_steps: int,
    log_interval: int,
    callback: IQLTrainingCallback | None = None,
) -> tuple[IQLTrainer, list[dict[str, float]]]:
    """Train one IQL checkpoint from a canonical dataset.

    The function performs no environment interaction. It validates the dataset,
    fits observation normalization, allows the callback to resolve sweep
    parameters, executes gradient updates, and writes both the checkpoint and
    interval-averaged history.

    Args:
        dataset_path: Canonical offline NPZ dataset.
        checkpoint_path: Destination for model and optimizer state.
        config_values: IQL architecture and optimization parameters.
        n_steps: Baseline number of offline minibatch updates. A tracking
            callback may override this value during a W&B sweep.
        log_interval: Updates averaged into each history and callback event.
        callback: Training lifecycle callback. When omitted, an inert callback
            is created, so training has no W&B side effects.

    Returns:
        The trained ``IQLTrainer`` and its interval-averaged metric history.
    """

    dataset = OfflineDataset.load(dataset_path)
    callback = callback or IQLTrainingCallback()
    metadata = IQLRunMetadata(
        dataset_path=dataset_path,
        dataset_hash=dataset_sha256(dataset_path),
        checkpoint_path=checkpoint_path,
        requested_steps=n_steps,
        log_interval=log_interval,
        transition_count=dataset.n_transitions,
        episode_count=int(dataset.episode_ids.size),
        observation_dim=dataset.observation_dim,
        represented_action_count=int(np.unique(dataset.actions).size),
        python_version=platform.python_version(),
        torch_version=version("torch"),
        torchrl_version=version("torchrl"),
        tensordict_version=version("tensordict"),
    )
    # Include the update budget while resolving sweep parameters. It is removed
    # again before constructing IQLConfig because it controls the training loop,
    # not the IQL networks or losses.
    training_config = {**dict(config_values), "n_steps": n_steps}
    resolved_config = callback.start(training_config, metadata)
    resolved_n_steps = int(resolved_config.pop("n_steps"))
    normalization = fit_normalization(dataset.observations)
    trainer = IQLTrainer.for_dataset(
        dataset,
        resolved_config,
        dataset_path=dataset_path,
        normalization=normalization,
    )

    def log_metrics(step: int, metrics: dict[str, float]) -> None:
        """Forward trainer metrics through the configured lifecycle callback."""

        callback.on_train_metrics(step, metrics)

    history = trainer.train(
        dataset,
        n_steps=resolved_n_steps,
        callback=log_metrics,
        log_interval=log_interval,
    )
    trainer.save(checkpoint_path)
    history_path = checkpoint_path.with_suffix(".history.json")
    history_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
    callback.on_checkpoint_saved(checkpoint_path, history_path)
    logger.info(
        "Saved IQL checkpoint to %s (dataset sha256=%s).",
        checkpoint_path,
        dataset_sha256(dataset_path),
    )
    return trainer, history


def run_training(
    *,
    dataset_path: Path,
    checkpoint_path: Path,
    config_values: Mapping[str, Any],
    n_steps: int,
    log_interval: int,
    callback: IQLTrainingCallback,
) -> tuple[IQLTrainer, list[dict[str, float]]]:
    """Run standalone training and guarantee callback finalization.

    Sweep trials use :func:`train_iql` directly because their callback must stay
    active for the subsequent simulation validation. This wrapper is intended
    for the standalone training entry point, where saving the checkpoint
    completes the run.

    Args:
        dataset_path: Canonical offline dataset passed to ``train_iql``.
        checkpoint_path: Output checkpoint passed to ``train_iql``.
        config_values: IQL algorithm configuration.
        n_steps: Requested gradient-update count.
        log_interval: Metric aggregation interval in gradient updates.
        callback: Callback finalized on both success and failure.

    Returns:
        The trainer and metric history returned by ``train_iql``.
    """

    error: BaseException | None = None
    try:
        return train_iql(
            dataset_path=dataset_path,
            checkpoint_path=checkpoint_path,
            config_values=dict(config_values),
            n_steps=n_steps,
            log_interval=log_interval,
            callback=callback,
        )
    except BaseException as caught_error:
        error = caught_error
        raise
    finally:
        callback.finish(error)


def main() -> None:
    """Train IQL with W&B tracking using the selected dataset and checkpoint."""

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    config_path = IQL_ROOT / "config.json"
    dataset_path = HNHT_ROOT / "results" / "iql_datasets" / "automatic_simulation_v0.1.npz"
    checkpoint_path = HNHT_ROOT / "results" / "iql_training" / "model.pt"
    config = load_config(config_path)
    config_values = dict(config["agent_specific"])
    n_steps = int(config_values.pop("n_steps"))
    log_interval = int(config_values.pop("log_interval"))

    run_training(
        dataset_path=dataset_path.resolve(),
        checkpoint_path=checkpoint_path.resolve(),
        config_values=config_values,
        n_steps=n_steps,
        log_interval=log_interval,
        callback=IQLWandbCallback(
            project="eta_hnht_only",
            entity="ETA-Research-Factory",
            run_name="iql_training",
            tags=["iql", "offline_rl", "simulation_data"],
            directory=WANDB_ROOT,
        ),
    )


if __name__ == "__main__":
    main()
