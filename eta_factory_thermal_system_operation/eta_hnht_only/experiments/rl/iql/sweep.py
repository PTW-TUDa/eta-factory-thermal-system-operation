from __future__ import annotations

from pathlib import Path

import yaml

from eta_factory_thermal_system_operation.drl_utils.iql.callbacks import (
    IQLWandbCallback,
    IQLWandbSweep,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.evaluate_simulation import (
    SECONDS_PER_DAY,
    evaluate_iql,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.train import (
    IQL_ROOT,
    load_config,
    train_iql,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

# Experiment settings: edit these values before running this module.
DATASET_PATH = HNHT_ROOT / "results" / "iql_datasets" / "automatic_simulation_v0.1.npz"
SWEEP_CONFIG_PATH = IQL_ROOT / "sweeps" / "sweep.yaml"
WANDB_PROJECT = "eta_hnht_only"
WANDB_ENTITY = "ETA-Research-Factory"
SWEEP_TRIAL_COUNT = 80


def validation_config() -> dict:
    """Return the fixed seven-day scenario used only for sweep selection.

    This interval starts after the simulation dataset and ends before the
    untouched 14-day benchmark. Fixed storage temperatures remove initialization
    noise when comparing hyperparameter trials.
    """

    return {
        "settings": {
            "scenario_time_begin": "2025-09-01 00:00",
            "scenario_time_end": "2025-09-08 00:00",
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 7,
            "sampling_time": 180,
            "plot_interval": 1,
            "use_random_time_slice": False,
        },
        "environment_specific": {
            "save_wandb_summary_on_render": True,
            "consider_algorithm_permission": False,
            "buffer_storage_upper_init_range": [60, 60],
            "buffer_storage_mid_init_range": [50, 50],
            "buffer_storage_lower_init_range": [45, 45],
            "vsi_storage_upper_init_range": [65, 65],
            "vsi_storage_mid_init_range": [55, 55],
            "vsi_storage_lower_init_range": [53.5, 53.5],
        },
    }


def run_trial(
    *,
    callback: IQLWandbCallback,
    dataset_path: Path,
) -> None:
    """Train one sweep candidate and evaluate it on the validation scenario.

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
            config_overwrite=validation_config(),
            series_name="iql_sweep_validation",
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
        directory=HNHT_ROOT / "results" / "iql_sweep",
    )
    coordinator.run(
        lambda callback: run_trial(
            callback=callback,
            dataset_path=DATASET_PATH.resolve(),
        )
    )


if __name__ == "__main__":
    main()
