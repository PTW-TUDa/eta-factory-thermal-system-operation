"""Reusable orchestration for offline IQL training runs."""

from __future__ import annotations

import json
import logging
import platform
from collections.abc import Mapping
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.utils.rl_utils.iql.callbacks import (
    IQLRunMetadata,
    IQLTrainingCallback,
)
from eta_factory_thermal_system_operation.utils.rl_utils.iql.dataset import (
    OfflineDataset,
    dataset_sha256,
    fit_normalization,
)
from eta_factory_thermal_system_operation.utils.rl_utils.iql.trainer import IQLTrainer

logger = logging.getLogger(__name__)


def load_config(path: Path) -> dict[str, Any]:
    """Load an IQL experiment JSON configuration."""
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
    """Train one IQL checkpoint from a canonical offline dataset."""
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
    """Run standalone training and guarantee callback finalization."""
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
