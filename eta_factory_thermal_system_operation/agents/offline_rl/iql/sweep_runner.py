"""Reusable IQL sweep orchestration with caller-supplied evaluation."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

import yaml

from eta_factory_thermal_system_operation.agents.offline_rl.iql.callbacks import IQLWandbCallback, IQLWandbSweep
from eta_factory_thermal_system_operation.agents.offline_rl.iql.trainer import IQLTrainer
from eta_factory_thermal_system_operation.agents.offline_rl.iql.training import load_config, train_iql

CheckpointEvaluator = Callable[[Path, Path, int], Mapping[str, float]]


class IQLSweepRunner:
    """Train each sweep candidate and evaluate checkpoints at fixed intervals."""

    def __init__(
        self,
        *,
        dataset_path: Path,
        training_config_path: Path,
        sweep_config_path: Path,
        results_root: Path,
        sweep_name: str,
        project: str,
        entity: str | None,
        wandb_directory: Path,
        evaluate_checkpoint: CheckpointEvaluator,
        evaluation_interval: int,
    ) -> None:
        self.dataset_path = Path(dataset_path).resolve()
        self.training_config_path = Path(training_config_path)
        self.sweep_config_path = Path(sweep_config_path)
        self.sweep_results = Path(results_root) / sweep_name
        self.sweep_name = sweep_name
        self.project = project
        self.entity = entity
        self.wandb_directory = Path(wandb_directory)
        self.evaluate_checkpoint = evaluate_checkpoint
        self.evaluation_interval = evaluation_interval

    def _run_trial(self, callback: IQLWandbCallback) -> None:
        """Train one numbered candidate and log each evaluation to its run."""
        config = load_config(self.training_config_path)
        config_values = dict(config["settings"]["agent"])
        n_steps = int(config_values.pop("n_steps"))
        log_interval = int(config_values.pop("log_interval"))

        trial_name = callback.run_name.rsplit("/", maxsplit=1)[-1]
        trial_results = self.sweep_results / trial_name
        checkpoint = trial_results / "training" / "model.pt"

        def evaluate_step(trainer: IQLTrainer, step: int) -> None:
            step_checkpoint = trial_results / "training" / f"step_{step:06d}.pt"
            trainer.save(step_checkpoint)
            metrics = self.evaluate_checkpoint(step_checkpoint, trial_results, step)
            callback.on_evaluation_end(metrics, step=step)

        error: BaseException | None = None
        try:
            train_iql(
                dataset_path=self.dataset_path,
                checkpoint_path=checkpoint,
                config_values=config_values,
                n_steps=n_steps,
                log_interval=log_interval,
                callback=callback,
                evaluation_interval=self.evaluation_interval,
                on_evaluation=evaluate_step,
            )
        except BaseException as caught_error:
            error = caught_error
            raise
        finally:
            callback.finish(error)

    def _coordinator(self) -> IQLWandbSweep:
        """Snapshot sweep settings and continue numbering after existing trials."""
        sweep_config = yaml.safe_load(self.sweep_config_path.read_text(encoding="utf-8"))
        effective_config = {**sweep_config, "name": self.sweep_name}
        self.sweep_results.mkdir(parents=True, exist_ok=True)
        (self.sweep_results / "sweep.yaml").write_text(
            yaml.safe_dump(effective_config, sort_keys=False),
            encoding="utf-8",
        )
        existing_numbers = [
            int(path.name) for path in self.sweep_results.iterdir() if path.is_dir() and path.name.isdigit()
        ]
        return IQLWandbSweep(
            sweep_config=sweep_config,
            sweep_name=self.sweep_name,
            project=self.project,
            entity=self.entity,
            directory=self.wandb_directory,
            first_trial_number=max(existing_numbers, default=-1) + 1,
        )

    def create_sweep(self) -> str:
        """Create the configured sweep in W&B without starting an agent."""
        return self._coordinator().create_sweep()

    def run_sweep(self, *, sweep_id: str, count: int) -> None:
        """Continue an existing W&B sweep with additional numbered trials."""
        self._coordinator().run_sweep(sweep_id=sweep_id, trial=self._run_trial, count=count)

    def create_and_run_sweep(self, *, count: int) -> str:
        """Create a W&B sweep and immediately run its numbered trials."""
        return self._coordinator().create_and_run_sweep(trial=self._run_trial, count=count)
