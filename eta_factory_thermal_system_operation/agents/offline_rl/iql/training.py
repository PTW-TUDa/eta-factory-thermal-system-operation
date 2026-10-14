"""Reusable orchestration for offline IQL training runs."""

from __future__ import annotations

import json
import logging
import platform
from collections.abc import Callable, Mapping
from importlib.metadata import version
from pathlib import Path
from typing import Any

import numpy as np

from eta_factory_thermal_system_operation.agents.offline_rl.common.dataset import OfflineDataset, dataset_sha256
from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import (
    IQLRunMetadata,
    IQLTrainingCallback,
)
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLTrainer

logger = logging.getLogger(__name__)


def train_iql(
    *,
    dataset_path: Path,
    config_values: Mapping[str, Any],
    n_steps: int,
    log_interval: int,
    callback: IQLTrainingCallback | None = None,
    evaluation_interval: int | None = None,
    on_evaluation: Callable[[IQLTrainer, int], None] | None = None,
) -> tuple[IQLTrainer, list[dict[str, float]]]:
    """Train IQL on a canonical offline dataset without saving the result.

    Args:
        dataset_path: Canonical NPZ dataset.
        config_values: :class:`IQLConfig` settings excluding ``observation_dim``.
        n_steps: Number of gradient updates.
        log_interval: Updates averaged into one metric row.
        callback: Optional observer of training and evaluation events.
        evaluation_interval: Updates between ``on_evaluation`` calls.
        on_evaluation: Hook receiving the trainer at each evaluation step and
            at the final step, for example to save and evaluate a checkpoint.

    Returns:
        Trained trainer and interval-averaged metric history.
    """

    dataset = OfflineDataset.load(dataset_path)
    dataset_hash = dataset_sha256(dataset_path)
    callback = callback or IQLTrainingCallback()
    trainer = IQLTrainer.for_dataset(dataset, config_values, dataset_hash=dataset_hash)
    callback.on_train_start(
        trainer.config,
        IQLRunMetadata(
            dataset_path=Path(dataset_path),
            dataset_hash=dataset_hash,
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
        ),
    )
    logger.info("Training IQL on %s (dataset sha256=%s).", dataset_path, dataset_hash)
    history = trainer.train(
        dataset,
        n_steps=n_steps,
        callback=callback.on_train_metrics,
        log_interval=log_interval,
        evaluation_interval=evaluation_interval,
        on_evaluation=on_evaluation,
    )
    return trainer, history


def write_history(history: list[dict[str, float]], path: Path) -> Path:
    """Write interval-averaged training metrics as JSON."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(history, indent=2), encoding="utf-8")
    return path


def save_model(
    trainer: IQLTrainer,
    history: list[dict[str, float]],
    checkpoint_path: Path,
    *,
    callback: IQLTrainingCallback | None = None,
) -> Path:
    """Save the trained checkpoint with its ``.history.json`` and notify ``callback``."""

    checkpoint_path = trainer.save(checkpoint_path)
    history_path = write_history(history, checkpoint_path.with_suffix(".history.json"))
    if callback is not None:
        callback.on_checkpoint_saved(checkpoint_path, history_path)
    logger.info("Saved IQL checkpoint to %s.", checkpoint_path)
    return checkpoint_path
