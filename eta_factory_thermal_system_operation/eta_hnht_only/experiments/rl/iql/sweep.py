from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.simulation_sweep import (
    IQLSimulationSweep,
)
from eta_factory_thermal_system_operation.paths import WANDB_ROOT


def main() -> None:
    """Configure and run an IQL hyperparameter sweep."""

    sweep = IQLSimulationSweep(
        dataset_path=(IQL_ROOT / "data_sources" / "real_world" / "data" / "04_eneffco_dataset.npz").resolve(),
        sweep_config_path=IQL_ROOT / "sweeps" / "sweep.yaml",
        sweep_name="iql_sweep_realworld_dataset_0",
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        wandb_directory=WANDB_ROOT,
        evaluation_name="single_14_day",
    )
    sweep.create_and_run_sweep(count=80)
    # sweep.run_sweep(sweep_id="existing-sweep-id", count=80)  # noqa: ERA001


if __name__ == "__main__":
    main()
