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

from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import (
    IQLRunMetadata,
    IQLTrainingCallback,
)
from eta_factory_thermal_system_operation.agents.offline_rl.iql.dataset import (
    OfflineDataset,
    dataset_sha256,
    fit_normalization,
)
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLTrainer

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
    evaluation_interval: int | None = None,
    on_evaluation: Callable[[IQLTrainer, int], None] | None = None,
) -> tuple[IQLTrainer, list[dict[str, float]]]:
    """Train one IQL checkpoint from a canonical offline dataset."""
    if n_steps <= 0:
        raise ValueError("n_steps must be positive.")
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
    resolved_config = callback.start(config_values, metadata)
    normalization = fit_normalization(dataset.observations)
    trainer = IQLTrainer.for_dataset(
        dataset,
        resolved_config,
        dataset_path=dataset_path,
        normalization=normalization,
    )

    def log_metrics(step: int, metrics: dict[str, float]) -> None:
        callback.on_train_metrics(step, metrics)

    if (evaluation_interval is None) != (on_evaluation is None):
        raise ValueError("evaluation_interval and on_evaluation must be supplied together.")
    if evaluation_interval is not None and evaluation_interval <= 0:
        raise ValueError("evaluation_interval must be positive.")
    history = trainer.train(
        dataset,
        n_steps=n_steps,
        callback=log_metrics,
        log_interval=log_interval,
        evaluation_interval=evaluation_interval,
        on_evaluation=on_evaluation,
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
    on_training_end: Callable[[IQLTrainer], None] | None = None,
) -> tuple[IQLTrainer, list[dict[str, float]]]:
    """Run standalone training, optional evaluation, and callback finalization."""
    error: BaseException | None = None
    try:
        trainer, history = train_iql(
            dataset_path=dataset_path,
            checkpoint_path=checkpoint_path,
            config_values=dict(config_values),
            n_steps=n_steps,
            log_interval=log_interval,
            callback=callback,
        )
        if on_training_end is not None:
            on_training_end(trainer)
        return trainer, history
    except BaseException as caught_error:
        error = caught_error
        raise
    finally:
        callback.finish(error)
