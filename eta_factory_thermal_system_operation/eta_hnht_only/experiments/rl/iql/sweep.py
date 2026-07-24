from __future__ import annotations

from pathlib import Path

import matplotlib
import yaml

# W&B executes sweep trials in a worker thread. Select the file-only backend
# before ETA Ctrl imports any plotting modules so Tkinter is never initialized.
matplotlib.use("Agg")

from eta_factory_thermal_system_operation.drl_utils.iql.callbacks import (
    IQLWandbCallback,
    IQLWandbSweep,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.evaluate_simulation import (
    evaluate_iql,
    evaluation_config,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.train import (
    IQL_ROOT,
    load_config,
    train_iql,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.paths import WANDB_ROOT

# Experiment settings: edit these values before running this module.
DATASET_PATH = HNHT_ROOT / "results" / "iql_datasets" / "automatic_simulation_v0.1.npz"
SWEEP_CONFIG_PATH = IQL_ROOT / "sweeps" / "sweep.yaml"
WANDB_PROJECT = "eta_hnht_only"
WANDB_ENTITY = "ETA-Research-Factory"
SWEEP_TRIAL_COUNT = 80


def run_trial(
    *,
    callback: IQLWandbCallback,
    dataset_path: Path,
) -> None:
    """Train one sweep candidate and evaluate it on the 14-day scenario.

    The supplied callback initializes W&B from inside :func:`train_iql`, where
    sweep overrides—including the number of gradient updates—are available
    before training starts. It remains open until simulation KPIs have been
    logged and is finalized on success or error.
    """

    config = load_config(IQL_ROOT / "config.json")
    config_values = dict(config["agent_specific"])
    n_steps = int(config_values.pop("n_steps"))
    log_interval = int(config_values.pop("log_interval"))
    run_name = callback.run_name
    checkpoint = HNHT_ROOT / "results" / "iql_sweep" / run_name / "model.pt"
    error: BaseException | None = None
    try:
        train_iql(
            dataset_path=dataset_path,
            checkpoint_path=checkpoint,
            config_values=config_values,
            n_steps=n_steps,
            log_interval=log_interval,
            callback=callback,
        )
        evaluate_iql(
            checkpoint_path=checkpoint,
            config_overwrite=evaluation_config(),
            series_name="iql_sweep_evaluation",
            run_name=run_name,
            callback=callback,
        )
    except BaseException as caught_error:
        error = caught_error
        raise
    finally:
        callback.finish(error)


def main() -> None:
    """Delegate W&B sweep registration and agent execution to the coordinator."""

    sweep_config = yaml.safe_load(SWEEP_CONFIG_PATH.read_text(encoding="utf-8"))
    coordinator = IQLWandbSweep(
        sweep_config=sweep_config,
        project=WANDB_PROJECT,
        entity=WANDB_ENTITY,
        count=SWEEP_TRIAL_COUNT,
        directory=WANDB_ROOT,
    )
    coordinator.run(
        lambda callback: run_trial(
            callback=callback,
            dataset_path=DATASET_PATH.resolve(),
        )
    )


if __name__ == "__main__":
    main()
