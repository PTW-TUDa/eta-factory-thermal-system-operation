"""Random-search W&B sweeps for offline IQL with caller-supplied evaluation.

Every key in the sweep YAML ``parameters`` must be an :class:`IQLConfig`
setting, ``n_steps``, ``log_interval``, or ``architecture_space``; anything
else is rejected before the sweep is registered.

Network architectures are not sampled by W&B. ``architecture_space`` is a
fixed value listing candidate layer counts, widths, activations, and layer-norm
flags. For every trial the runner draws the actor, critic, and value networks
independently, choosing width, activation, and layer norm separately for each
hidden layer. The draw is seeded by the IQL seed and W&B run ID, and the result
is logged as ``actor_architecture``, ``critic_architecture``, and
``value_architecture``.
"""

from __future__ import annotations

import math
import random
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import wandb
import yaml

from eta_factory_thermal_system_operation.agents.offline_rl.common.networks import NetworkSpec
from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import IQLWandbLogger
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import NETWORKS, IQLConfig, IQLTrainer
from eta_factory_thermal_system_operation.agents.offline_rl.iql.training import train_iql, write_history

CheckpointEvaluator = Callable[[Path, Path, int], Mapping[str, float]]
ARCHITECTURE_SPACE = "architecture_space"
BUDGET_SETTINGS = ("n_steps", "log_interval")
ARCHITECTURE_CHOICES = ("layer_count", "hidden_dim", "activation", "layer_norm")


def sample_network_spec(space: Mapping[str, Sequence[Any]], rng: random.Random) -> NetworkSpec:
    """Draw a layer count, then width, activation, and layer norm per layer."""

    missing = set(ARCHITECTURE_CHOICES) - set(space)
    if missing:
        raise ValueError(f"{ARCHITECTURE_SPACE} is missing {sorted(missing)}.")
    layer_count = int(rng.choice(space["layer_count"]))
    return NetworkSpec(
        hidden_dims=tuple(int(rng.choice(space["hidden_dim"])) for _ in range(layer_count)),
        activations=tuple(str(rng.choice(space["activation"])) for _ in range(layer_count)),
        layer_norms=tuple(bool(rng.choice(space["layer_norm"])) for _ in range(layer_count)),
    )


def resolve_trial_config(
    sweep_values: Mapping[str, Any],
    rng: random.Random,
) -> tuple[dict[str, Any], int, int]:
    """Split one trial's W&B values into IQL settings and update budget.

    Returns:
        IQL settings with sampled networks, ``n_steps``, and ``log_interval``.
    """

    values = dict(sweep_values)
    n_steps, log_interval = (int(values.pop(name)) for name in BUDGET_SETTINGS)
    space = values.pop(ARCHITECTURE_SPACE, None)
    if space is not None:
        fixed = set(NETWORKS) & values.keys()
        if fixed:
            raise ValueError(f"Networks {sorted(fixed)} cannot be fixed while {ARCHITECTURE_SPACE} is sampled.")
        values.update({network: sample_network_spec(space, rng) for network in NETWORKS})
    return values, n_steps, log_interval


@dataclass(frozen=True)
class WandbDestination:
    """W&B project, entity, local working directory, and tags for sweep trial runs."""

    project: str
    entity: str | None
    directory: Path
    tags: tuple[str, ...] = ("iql", "offline-rl", "sweep")


class IQLSweepRunner:
    """Register W&B random-search sweeps and run their trials locally.

    Each trial trains on the offline dataset and evaluates a checkpoint every
    ``evaluation_interval`` updates and at the final update. Step checkpoints
    are kept under ``<trial>/training/``. The checkpoint with the best
    ``objective_metric``, according to the sweep's ``metric.goal``, is copied
    to ``<trial>/model.pt`` and its value is logged under the sweep's
    ``metric.name``. Keeping ``model.pt`` outside ``training/`` prevents
    checkpoint studies from evaluating the same weights twice.
    """

    def __init__(
        self,
        *,
        dataset_path: Path,
        sweep_config_path: Path,
        results_root: Path,
        sweep_name: str,
        wandb_destination: WandbDestination,
        evaluate_checkpoint: CheckpointEvaluator,
        evaluation_interval: int,
        objective_metric: str,
        evaluation_prefixes: Sequence[str] = (),
    ) -> None:
        self.dataset_path = Path(dataset_path).resolve()
        self.sweep_config = {
            **yaml.safe_load(Path(sweep_config_path).read_text(encoding="utf-8")),
            "name": sweep_name,
        }
        _validate_sweep_config(self.sweep_config)
        self.sweep_results = Path(results_root) / sweep_name
        self.sweep_name = sweep_name
        self.wandb_destination = wandb_destination
        self.evaluate_checkpoint = evaluate_checkpoint
        self.evaluation_interval = evaluation_interval
        self.objective_metric = objective_metric
        self.evaluation_prefixes = tuple(evaluation_prefixes)
        self._next_trial = 0

    def create_sweep(self) -> str:
        """Register the configured sweep in W&B and return its identifier."""

        destination = self.wandb_destination
        return str(wandb.sweep(self.sweep_config, project=destination.project, entity=destination.entity))

    def run_sweep(self, *, sweep_id: str, count: int) -> None:
        """Run ``count`` local trials for a new or existing W&B sweep."""

        if count <= 0:
            raise ValueError("Sweep trial count must be positive.")
        self._prepare_results()
        destination = self.wandb_destination
        wandb.agent(
            sweep_id,
            function=self._run_trial,
            count=count,
            project=destination.project,
            entity=destination.entity,
        )

    def create_and_run_sweep(self, *, count: int) -> str:
        """Create a W&B sweep, run its local trials, and return its identifier."""

        sweep_id = self.create_sweep()
        self.run_sweep(sweep_id=sweep_id, count=count)
        return sweep_id

    def _prepare_results(self) -> None:
        """Snapshot sweep settings and continue numbering after existing trials."""

        self.sweep_results.mkdir(parents=True, exist_ok=True)
        (self.sweep_results / "sweep.yaml").write_text(
            yaml.safe_dump(self.sweep_config, sort_keys=False),
            encoding="utf-8",
        )
        existing = [int(path.name) for path in self.sweep_results.iterdir() if path.is_dir() and path.name.isdigit()]
        self._next_trial = max(existing, default=-1) + 1

    def _run_trial(self) -> None:
        """Create one W&B run, train the sampled candidate, and evaluate it."""

        trial_name = f"{self._next_trial:03d}"
        self._next_trial += 1
        destination = self.wandb_destination
        with wandb.init(
            project=destination.project,
            entity=destination.entity,
            name=f"{self.sweep_name}/{trial_name}",
            tags=list(destination.tags),
            group=self.sweep_name,
            job_type="iql-sweep-trial",
            dir=str(destination.directory),
            save_code=True,
            reinit="finish_previous",
        ) as run:
            rng = random.Random(f"{run.config.get('seed')}:{run.id}")
            config_values, n_steps, log_interval = resolve_trial_config(dict(run.config), rng)
            self._train_trial(run, self.sweep_results / trial_name, config_values, n_steps, log_interval)

    def _train_trial(
        self,
        run: Any,
        trial_results: Path,
        config_values: Mapping[str, Any],
        n_steps: int,
        log_interval: int,
    ) -> None:
        """Train, evaluate each step checkpoint, and keep the best one as ``model.pt``."""

        logger = IQLWandbLogger(run, evaluation_prefixes=self.evaluation_prefixes)
        best_model = trial_results / "model.pt"
        best_metric = self.sweep_config["metric"]["name"]
        best_step_metric = f"{best_metric.rsplit('/', maxsplit=1)[0]}/best_step"
        minimize = self.sweep_config["metric"]["goal"] == "minimize"
        best_value: float | None = None

        def evaluate_step(trainer: IQLTrainer, step: int) -> None:
            nonlocal best_value
            step_checkpoint = trainer.save(trial_results / "training" / f"step_{step:06d}.pt")
            metrics = dict(self.evaluate_checkpoint(step_checkpoint, trial_results, step))
            value = metrics.get(self.objective_metric)
            if _is_improvement(value, best_value, minimize=minimize):
                best_value = value
                shutil.copy2(step_checkpoint, best_model)
                metrics.update({best_metric: value, best_step_metric: step})
            logger.on_evaluation_end(metrics, step=step)

        _, history = train_iql(
            dataset_path=self.dataset_path,
            config_values=config_values,
            n_steps=n_steps,
            log_interval=log_interval,
            callback=logger,
            evaluation_interval=self.evaluation_interval,
            on_evaluation=evaluate_step,
        )
        history_path = write_history(history, trial_results / "training_history.json")
        if best_model.exists():
            logger.on_checkpoint_saved(best_model, history_path)


def _is_improvement(value: float | None, best: float | None, *, minimize: bool) -> bool:
    """Return whether a finite objective value beats the best value so far."""

    if value is None or not math.isfinite(value):
        return False
    if best is None:
        return True
    return value < best if minimize else value > best


def _validate_sweep_config(sweep_config: Mapping[str, Any]) -> None:
    """Reject sweep settings that would be ignored or cannot be ranked."""

    metric = sweep_config.get("metric", {})
    if not metric.get("name") or metric.get("goal") not in {"minimize", "maximize"}:
        raise ValueError("The sweep needs metric.name and metric.goal (minimize or maximize).")
    parameters = set(sweep_config.get("parameters", {}))
    allowed = IQLConfig.setting_names() | set(BUDGET_SETTINGS) | {ARCHITECTURE_SPACE}
    unknown = parameters - allowed
    if unknown:
        raise ValueError(f"Sweep parameters {sorted(unknown)} are not IQL settings and would be ignored.")
    missing = set(BUDGET_SETTINGS) - parameters
    if missing:
        raise ValueError(f"Sweep parameters must define {sorted(missing)}.")
