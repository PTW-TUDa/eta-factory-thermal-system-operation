from __future__ import annotations

import importlib
import logging
import math
import random
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from eta_factory_thermal_system_operation.agents.offline_rl.iql.dataset import dataset_sha256
from eta_factory_thermal_system_operation.paths import WANDB_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import metrics_with_nulls

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IQLRunMetadata:
    """Describe the immutable dataset and execution context of one IQL run.

    The callback receives this structure before the trainer and networks are
    constructed. Consequently, a tracking backend can record provenance and,
    for a sweep run, return hyperparameter overrides before training starts.
    """

    dataset_path: Path
    dataset_hash: str
    checkpoint_path: Path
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
        values["checkpoint_path"] = str(self.checkpoint_path)
        return values


class IQLTrainingCallback:
    """Define lifecycle hooks for offline IQL training and evaluation.

    The base implementation is intentionally a no-op callback. It allows the
    trainer to use one callback interface regardless of whether external
    tracking is enabled, while subclasses can own resources such as a W&B run.
    """

    def __init__(self, *, run_name: str = "iql_training") -> None:
        """Initialize inactive lifecycle state with a stable run identifier."""

        self._run_name = run_name
        self._started = False
        self._resolved_config: dict[str, Any] | None = None

    @property
    def run_name(self) -> str:
        """Return the stable local and external name assigned to this run."""

        return self._run_name

    @property
    def started(self) -> bool:
        """Report whether :meth:`start` has already initialized the callback."""

        return self._started

    def start(
        self,
        algorithm_config: Mapping[str, Any],
        metadata: IQLRunMetadata,
    ) -> dict[str, Any]:
        """Start a run and return the algorithm configuration to train with.

        Calling this method repeatedly is safe. The first call stores a copy of
        the configuration; later calls return the same resolved values. This
        idempotency lets sweep orchestration initialize a callback before
        delegating to the common training function.
        """

        del metadata
        if not self._started:
            self._resolved_config = dict(algorithm_config)
            self._started = True
        return dict(self._resolved_config or {})

    def on_train_metrics(self, step: int, metrics: Mapping[str, float]) -> None:
        """Receive metrics averaged over the trainer's latest log interval.

        Args:
            step: Cumulative number of gradient updates completed.
            metrics: Unprefixed scalar losses and diagnostics for the interval.
        """

        del step, metrics

    def on_checkpoint_saved(self, checkpoint_path: Path, history_path: Path) -> None:
        """Receive paths after checkpoint and history files are durable.

        Args:
            checkpoint_path: Saved trainer-state file.
            history_path: JSON file containing interval-averaged training metrics.
        """

        del checkpoint_path, history_path

    def on_evaluation_end(self, metrics: Mapping[str, float], *, step: int | None = None) -> None:
        """Receive aggregated simulation-validation or benchmark metrics.

        Args:
            metrics: Numeric KPI mapping, normally using ``eval/`` prefixes.
            step: Training update count for a periodic evaluation.
        """

        del metrics, step

    def finish(self, error: BaseException | None = None) -> None:
        """Release callback resources after recording success or failure.

        Args:
            error: Exception that ended the run, or ``None`` after success.
        """

        del error


class IQLWandbCallback(IQLTrainingCallback):
    """Own the complete Weights & Biases lifecycle for one IQL experiment.

    W&B is imported only when :meth:`start` is called. This keeps local,
    untracked training independent of W&B initialization side effects. During
    sweeps, values supplied by ``wandb.config`` override only keys already
    present in the IQL algorithm configuration; provenance fields can therefore
    never be passed accidentally to :class:`~IQLConfig`.
    """

    @property
    def wandb_run(self) -> Any:
        """Return the active W&B run for shared evaluation reporting."""
        return self._run

    def __init__(
        self,
        *,
        project: str,
        entity: str | None = None,
        run_name: str | None = None,
        tags: list[str] | None = None,
        group: str | None = None,
        job_type: str = "iql-training",
        directory: Path = WANDB_ROOT,
        mode: str | None = None,
        save_code: bool = True,
        log_model_artifact: bool = True,
    ) -> None:
        """Store W&B settings without importing or initializing the service.

        ``mode`` follows W&B semantics: ``None`` uses its configured default,
        while ``"online"``, ``"offline"``, and ``"disabled"`` are explicit.
        ``directory`` is the local W&B working directory, not the checkpoint
        path. Actual initialization is deferred to :meth:`start`.
        """

        stable_name = run_name or f"iql-{uuid.uuid4().hex[:10]}"
        super().__init__(run_name=stable_name)
        self.project = project
        self.entity = entity
        self.tags = list(tags or [])
        self.group = group
        self.job_type = job_type
        self.directory = Path(directory)
        self.mode = mode
        self.save_code = save_code
        self.log_model_artifact = log_model_artifact
        self._architecture_parameters: Mapping[str, Any] | None = None
        self._wandb: Any | None = None
        self._run: Any | None = None
        self._metadata: IQLRunMetadata | None = None
        self._best_reward_total: float | None = None

    def configure_architecture_sampling(self, parameters: Mapping[str, Any]) -> None:
        """Enable independent network draws from shared sweep spaces before starting."""
        if self.started:
            raise RuntimeError("Architecture sampling must be configured before starting the run.")
        self._architecture_parameters = {
            name: {"values": tuple(parameters[name]["values"])}
            for name in ("hidden_layer_count", "hidden_dim", "hidden_activation", "hidden_layer_norm")
        }

    def start(
        self,
        algorithm_config: Mapping[str, Any],
        metadata: IQLRunMetadata,
    ) -> dict[str, Any]:
        """Initialize W&B and resolve possible sweep hyperparameter values.

        Args:
            algorithm_config: Baseline IQL settings. Only these recognized keys
                may be replaced by values supplied through ``wandb.config``.
            metadata: Immutable dataset, output, software-version, and update-
                budget provenance attached to the run.

        Returns:
            IQL settings after applying recognized W&B sweep overrides.
        """

        if self.started:
            return dict(self._resolved_config or {})

        self._wandb = importlib.import_module("wandb")
        self._metadata = metadata
        self.directory.mkdir(parents=True, exist_ok=True)
        initial_config = {
            **dict(algorithm_config),
            "run": metadata.to_config(),
        }
        init_options = {
            "project": self.project,
            "entity": self.entity,
            "name": self.run_name,
            "config": initial_config,
            "tags": self.tags,
            "group": self.group,
            "job_type": self.job_type,
            "dir": str(self.directory),
            "save_code": self.save_code,
            "reinit": "finish_previous",
        }
        if self.mode is not None:
            init_options["mode"] = self.mode
        self._run = self._wandb.init(
            **init_options,
        )
        if self._run is None:
            raise RuntimeError("Weights & Biases did not return a run object.")

        external_config = dict(self._run.config)
        resolved_config = {name: external_config.get(name, value) for name, value in algorithm_config.items()}
        if "hidden_layer_count" in external_config:
            layer_count = int(external_config["hidden_layer_count"])
            if layer_count not in (1, 2, 3, 4):
                raise ValueError("hidden_layer_count must be between 1 and 4.")
            resolved_config["hidden_dims"] = [int(external_config["hidden_dim"])] * layer_count
            resolved_config["hidden_activations"] = [external_config["hidden_activation"]] * layer_count
            resolved_config["hidden_layer_norms"] = [external_config["hidden_layer_norm"]] * layer_count
            if self._architecture_parameters is not None:
                self._sample_network_architectures(resolved_config)
        self._resolved_config = resolved_config
        self._started = True
        self._run.config.update(
            {"resolved_iql_config": resolved_config},
            allow_val_change=True,
        )
        self._run.define_metric("trainer/step")
        self._run.define_metric("train/*", step_metric="trainer/step")
        for prefix in ("eval_primary", "eval_reward", "eval_secondary"):
            self._run.define_metric(f"{prefix}/*", step_metric="trainer/step")
        return dict(resolved_config)

    def _sample_network_architectures(self, resolved_config: dict[str, Any]) -> None:
        """Use W&B's draw for the actor and independent YAML draws for critic and value."""
        rng = random.Random(f"{resolved_config.get('seed', 123)}:{self._run.id}")
        for suffix in ("hidden_dims", "hidden_activations", "hidden_layer_norms"):
            resolved_config[f"actor_{suffix}"] = list(resolved_config[suffix])
        for network in ("critic", "value"):
            sampled = {
                name: rng.choice(self._architecture_parameters[name]["values"])
                for name in ("hidden_layer_count", "hidden_dim", "hidden_activation", "hidden_layer_norm")
            }
            layer_count = int(sampled["hidden_layer_count"])
            if layer_count not in (1, 2, 3, 4):
                raise ValueError("hidden_layer_count must be between 1 and 4.")
            resolved_config[f"{network}_hidden_dims"] = [int(sampled["hidden_dim"])] * layer_count
            resolved_config[f"{network}_hidden_activations"] = [sampled["hidden_activation"]] * layer_count
            resolved_config[f"{network}_hidden_layer_norms"] = [sampled["hidden_layer_norm"]] * layer_count

    def on_train_metrics(self, step: int, metrics: Mapping[str, float]) -> None:
        """Log interval-averaged losses and diagnostics under ``train/``.

        ``step`` is logged as ``trainer/step`` and configured as the shared
        x-axis for every ``train/*`` metric.
        """

        if self._run is None:
            return
        payload = {"trainer/step": step}
        payload.update({f"train/{name}": float(value) for name, value in metrics.items()})
        self._run.log(payload)

    def on_checkpoint_saved(self, checkpoint_path: Path, history_path: Path) -> None:
        """Record checkpoint provenance and optionally upload a model artifact.

        The summary always receives local paths and the checkpoint SHA-256.
        When artifact logging is enabled, checkpoint and history files are
        uploaded together with the source dataset fingerprint.
        """

        if self._run is None or self._wandb is None:
            return
        checkpoint_hash = dataset_sha256(checkpoint_path)
        self._run.summary.update(
            {
                "checkpoint/path": str(checkpoint_path),
                "checkpoint/sha256": checkpoint_hash,
                "checkpoint/history_path": str(history_path),
            }
        )
        if not self.log_model_artifact:
            return

        artifact = self._wandb.Artifact(
            name=f"{self._run.id}-iql-checkpoint",
            type="model",
            metadata={
                "checkpoint_sha256": checkpoint_hash,
                "dataset_sha256": self._metadata.dataset_hash if self._metadata is not None else None,
            },
        )
        artifact.add_file(str(checkpoint_path))
        artifact.add_file(str(history_path))
        self._run.log_artifact(artifact)

    def on_evaluation_end(self, metrics: Mapping[str, float], *, step: int | None = None) -> None:
        """Log evaluation KPIs and retain the lowest total cost for sweeps.

        The ordinary evaluation summary retains the latest KPIs. The separate
        best-reward summary is the sweep objective across evaluated checkpoints.
        """

        if self._run is None:
            return
        numeric_metrics = metrics_with_nulls({name: float(value) for name, value in metrics.items()})
        if step is not None:
            numeric_metrics["trainer/step"] = step
        self._run.log(numeric_metrics)
        self._run.summary.update(numeric_metrics)
        reward_total = numeric_metrics.get("eval_primary/reward_total")
        if (
            reward_total is not None
            and math.isfinite(reward_total)
            and (self._best_reward_total is None or reward_total < self._best_reward_total)
        ):
            self._best_reward_total = reward_total
            best_summary = {"eval_primary/best_reward_total": reward_total}
            if step is not None:
                best_summary["eval_primary/best_step"] = step
            self._run.summary.update(best_summary)

    def finish(self, error: BaseException | None = None) -> None:
        """Finish the W&B run exactly once and preserve the final run status."""

        if self._run is None:
            return
        if error is None:
            self._run.summary["run/status"] = "completed"
            exit_code = 0
        else:
            self._run.summary.update(
                {
                    "run/status": "failed",
                    "run/error_type": type(error).__name__,
                    "run/error": str(error),
                }
            )
            exit_code = 1
        self._run.finish(exit_code=exit_code)
        self._run = None


class IQLWandbSweep:
    """Register and execute a local W&B sweep through IQL callbacks.

    The coordinator contains the direct ``wandb.sweep`` and ``wandb.agent``
    calls so experiment entry points only supply configuration and trial logic.
    Each trial receives a fresh :class:`IQLWandbCallback` that owns its run.
    """

    def __init__(
        self,
        *,
        sweep_config: Mapping[str, Any],
        sweep_name: str,
        project: str,
        entity: str | None,
        directory: Path,
        tags: list[str] | None = None,
        first_trial_number: int = 0,
    ) -> None:
        """Store validated sweep registration and local-agent settings.

        Args:
            sweep_config: W&B sweep method, metric, and parameter definitions.
            sweep_name: Name shown in W&B and used as the prefix of each
                numbered trial name.
            project: Destination W&B project.
            entity: Optional W&B user or team.
            directory: Local directory used by every trial callback.
            tags: Optional common trial tags.
            first_trial_number: Number assigned to the first local trial. This
                allows a resumed sweep to continue local result numbering.
        """

        if first_trial_number < 0:
            raise ValueError("First trial number must not be negative.")
        self.sweep_config = {**dict(sweep_config), "name": sweep_name}
        self.sweep_name = sweep_name
        self.project = project
        self.entity = entity
        self.directory = Path(directory)
        self.tags = list(tags or ["iql", "offline-rl", "sweep"])
        self._trial_counter = first_trial_number

    def create_sweep(self) -> str:
        """Register the configured sweep in W&B and return its identifier."""

        wandb = importlib.import_module("wandb")
        sweep_id = wandb.sweep(
            self.sweep_config,
            project=self.project,
            entity=self.entity,
        )
        return str(sweep_id)

    def run_sweep(
        self,
        *,
        sweep_id: str,
        trial: Callable[[IQLWandbCallback], None],
        count: int,
    ) -> None:
        """Run local trials for a new or existing W&B sweep identifier."""

        if count <= 0:
            raise ValueError("Sweep trial count must be positive.")
        wandb = importlib.import_module("wandb")

        def execute_trial() -> None:
            """Create an isolated callback and delegate one W&B agent trial."""

            trial_name = f"{self._trial_counter:03d}"
            self._trial_counter += 1
            callback = IQLWandbCallback(
                project=self.project,
                entity=self.entity,
                run_name=f"{self.sweep_name}/{trial_name}",
                tags=self.tags,
                group=self.sweep_name,
                job_type="iql-sweep-trial",
                directory=self.directory,
            )
            parameters = self.sweep_config.get("parameters", {})
            if "hidden_layer_count" in parameters:
                callback.configure_architecture_sampling(parameters)
            trial(callback)

        wandb.agent(
            sweep_id,
            function=execute_trial,
            count=count,
            project=self.project,
            entity=self.entity,
        )

    def create_and_run_sweep(
        self,
        *,
        trial: Callable[[IQLWandbCallback], None],
        count: int,
    ) -> str:
        """Create a W&B sweep, run its local trials, and return its identifier."""

        sweep_id = self.create_sweep()
        self.run_sweep(sweep_id=sweep_id, trial=trial, count=count)
        return sweep_id
