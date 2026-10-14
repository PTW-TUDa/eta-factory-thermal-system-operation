"""Training hooks and Weights & Biases logging for offline IQL runs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import wandb

from eta_factory_thermal_system_operation.agents.offline_rl.common.dataset import dataset_sha256
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import NETWORKS, IQLConfig
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import metrics_with_nulls


@dataclass(frozen=True)
class IQLRunMetadata:
    """Describe the immutable dataset and software context of one IQL run."""

    dataset_path: Path
    dataset_hash: str
    requested_steps: int
    log_interval: int
    transition_count: int
    episode_count: int
    observation_dim: int
    represented_action_count: int
    python_version: str
    torch_version: str
    torchrl_version: str
    tensordict_version: str

    def to_config(self) -> dict[str, str | int]:
        """Return a JSON-serializable representation for experiment tracking."""

        values = asdict(self)
        values["dataset_path"] = str(self.dataset_path)
        return values


class IQLTrainingCallback:
    """Receive IQL training events; the base implementation ignores them.

    Callbacks only observe a run. They never change hyperparameters and never
    create or finish tracking runs; both belong to the caller.
    """

    def on_train_start(self, config: IQLConfig, metadata: IQLRunMetadata) -> None:
        """Receive the resolved configuration before the first update."""

        del config, metadata

    def on_train_metrics(self, step: int, metrics: Mapping[str, float]) -> None:
        """Receive metrics averaged over the trainer's latest log interval.

        Args:
            step: Cumulative number of gradient updates completed.
            metrics: Unprefixed scalar losses and diagnostics for the interval.
        """

        del step, metrics

    def on_evaluation_end(self, metrics: Mapping[str, float], *, step: int) -> None:
        """Receive aggregated simulation-evaluation metrics for one checkpoint.

        Args:
            metrics: Numeric KPI mapping, normally using ``eval_*/`` prefixes.
            step: Training update count of the evaluated checkpoint.
        """

        del metrics, step

    def on_checkpoint_saved(self, checkpoint_path: Path, history_path: Path) -> None:
        """Receive paths after the final model and history files are written."""

        del checkpoint_path, history_path


class IQLWandbLogger(IQLTrainingCallback):
    """Log IQL training to an existing Weights & Biases run.

    The caller creates, configures, and finishes the run, normally with
    ``with wandb.init(...) as run:``. This class only logs to it.
    """

    def __init__(
        self,
        run: Any,
        *,
        evaluation_prefixes: Sequence[str] = (),
        log_model_artifact: bool = True,
    ) -> None:
        """Define ``trainer/step`` as x-axis for training and evaluation metrics.

        Args:
            run: Active W&B run.
            evaluation_prefixes: Metric groups, such as ``"eval_primary"``,
                logged against ``trainer/step`` by :meth:`on_evaluation_end`.
            log_model_artifact: Upload the final checkpoint and history.
        """

        self.run = run
        self.log_model_artifact = log_model_artifact
        self._dataset_hash: str | None = None
        run.define_metric("trainer/step")
        for prefix in ("train", *evaluation_prefixes):
            run.define_metric(f"{prefix}/*", step_metric="trainer/step")

    def on_train_start(self, config: IQLConfig, metadata: IQLRunMetadata) -> None:
        """Store the resolved configuration, readable architectures, and provenance."""

        self._dataset_hash = metadata.dataset_hash
        self.run.config.update(
            {
                "resolved_iql_config": asdict(config),
                **{f"{network}_architecture": getattr(config, network).describe() for network in NETWORKS},
                "run": metadata.to_config(),
            },
            allow_val_change=True,
        )

    def on_train_metrics(self, step: int, metrics: Mapping[str, float]) -> None:
        """Log interval-averaged losses and diagnostics under ``train/``."""

        payload = {"trainer/step": step}
        payload.update({f"train/{name}": float(value) for name, value in metrics.items()})
        self.run.log(payload)

    def on_evaluation_end(self, metrics: Mapping[str, float], *, step: int) -> None:
        """Log evaluation KPIs and keep the latest values in the run summary.

        Non-finite values are logged as ``None`` so that an unavailable KPI
        clears the value of a previous checkpoint.
        """

        numeric_metrics = metrics_with_nulls({name: float(value) for name, value in metrics.items()})
        numeric_metrics["trainer/step"] = step
        self.run.log(numeric_metrics)
        self.run.summary.update(numeric_metrics)

    def on_checkpoint_saved(self, checkpoint_path: Path, history_path: Path) -> None:
        """Record checkpoint provenance and optionally upload a model artifact."""

        checkpoint_hash = dataset_sha256(checkpoint_path)
        self.run.summary.update(
            {
                "checkpoint/path": str(checkpoint_path),
                "checkpoint/sha256": checkpoint_hash,
                "checkpoint/history_path": str(history_path),
            }
        )
        if not self.log_model_artifact:
            return

        artifact = wandb.Artifact(
            name=f"{self.run.id}-iql-checkpoint",
            type="model",
            metadata={"checkpoint_sha256": checkpoint_hash, "dataset_sha256": self._dataset_hash},
        )
        artifact.add_file(str(checkpoint_path))
        artifact.add_file(str(history_path))
        self.run.log_artifact(artifact)
