from __future__ import annotations

from pathlib import Path

import matplotlib
import yaml

# W&B executes sweep trials in a worker thread. Select the file-only backend
# before ETA Ctrl imports plotting modules so Tkinter is never initialized.
matplotlib.use("Agg")

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.wandb_reporting import WandbEvaluationCallback
from eta_factory_thermal_system_operation.utils.rl_utils.iql.callbacks import (
    IQLWandbCallback,
    IQLWandbSweep,
)
from eta_factory_thermal_system_operation.utils.rl_utils.iql.eta_ctrl_adapter import IQLEtaCtrl
from eta_factory_thermal_system_operation.utils.rl_utils.iql.training import load_config, train_iql


class IQLSimulationSweep:
    """Train IQL sweep trials and evaluate each one in the HNHT simulation."""

    def __init__(
        self,
        *,
        dataset_path: Path,
        sweep_config_path: Path,
        sweep_name: str,
        project: str,
        entity: str | None,
        wandb_directory: Path,
        evaluation_name: str = "single_14_day",
    ) -> None:
        """Store the inputs that define one concrete IQL simulation sweep."""

        self.dataset_path = dataset_path.resolve()
        self.sweep_config_path = sweep_config_path
        self.sweep_name = sweep_name
        self.project = project
        self.entity = entity
        self.wandb_directory = wandb_directory
        self.evaluation_name = evaluation_name
        self.sweep_results = HNHT_ROOT / "results" / "iql_sweeps" / sweep_name

    def _run_trial(self, callback: IQLWandbCallback) -> None:
        """Train one numbered candidate and run its 14-day evaluation."""

        config = load_config(IQL_ROOT / "config.json")
        config_values = dict(config["settings"]["agent"])
        n_steps = int(config_values.pop("n_steps"))
        log_interval = int(config_values.pop("log_interval"))

        trial_name = callback.run_name.rsplit("/", maxsplit=1)[-1]
        trial_results = self.sweep_results / trial_name
        checkpoint = trial_results / "training" / "model.pt"
        evaluation_series = "evaluation"
        evaluation_results_relpath = trial_results.relative_to(HNHT_ROOT).as_posix()

        error: BaseException | None = None
        try:
            train_iql(
                dataset_path=self.dataset_path,
                checkpoint_path=checkpoint,
                config_values=config_values,
                n_steps=n_steps,
                log_interval=log_interval,
                callback=callback,
            )
            evaluation = HNHTEvaluationRunner(self.evaluation_name)
            experiment = IQLEtaCtrl(
                root_path=HNHT_ROOT,
                config_name="config",
                config_relpath="experiments/rl/iql",
                checkpoint_path=checkpoint,
                config_overwrite=evaluation.config_overwrite(
                    {"paths": {"results_relpath": evaluation_results_relpath}}
                ),
            )
            evaluation.evaluate(
                experiment,
                series_name=evaluation_series,
                run_name="evaluation",
                callbacks=[WandbEvaluationCallback(callback.wandb_run)],
            )
        except BaseException as caught_error:
            error = caught_error
            raise
        finally:
            callback.finish(error)

    def _coordinator(self) -> IQLWandbSweep:
        """Prepare local sweep metadata and return the W&B coordinator."""

        sweep_config = yaml.safe_load(self.sweep_config_path.read_text(encoding="utf-8"))
        effective_sweep_config = {**sweep_config, "name": self.sweep_name}
        self.sweep_results.mkdir(parents=True, exist_ok=True)
        (self.sweep_results / "sweep.yaml").write_text(
            yaml.safe_dump(effective_sweep_config, sort_keys=False),
            encoding="utf-8",
        )

        existing_trial_numbers = [
            int(path.name) for path in self.sweep_results.iterdir() if path.is_dir() and path.name.isdigit()
        ]
        first_trial_number = max(existing_trial_numbers, default=-1) + 1
        return IQLWandbSweep(
            sweep_config=sweep_config,
            sweep_name=self.sweep_name,
            project=self.project,
            entity=self.entity,
            directory=self.wandb_directory,
            first_trial_number=first_trial_number,
        )

    def create_sweep(self) -> str:
        """Create the configured sweep in W&B without starting an agent."""

        return self._coordinator().create_sweep()

    def run_sweep(self, *, sweep_id: str, count: int) -> None:
        """Continue an existing W&B sweep with additional numbered trials."""

        self._coordinator().run_sweep(
            sweep_id=sweep_id,
            trial=self._run_trial,
            count=count,
        )

    def create_and_run_sweep(self, *, count: int) -> str:
        """Create a new W&B sweep and immediately run its numbered trials."""

        return self._coordinator().create_and_run_sweep(
            trial=self._run_trial,
            count=count,
        )
