from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.simulation_sweep import (
    IQLSimulationSweep,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.train import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.paths import WANDB_ROOT


def main() -> None:
    """Configure and run an IQL hyperparameter sweep."""

    sweep = IQLSimulationSweep(
        dataset_path=HNHT_ROOT / "results" / "iql_datasets" / "automatic_simulation_v0.1.npz",
        sweep_config_path=IQL_ROOT / "sweeps" / "sweep.yaml",
        sweep_name="iql_sweep_0",
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        wandb_directory=WANDB_ROOT,
    )
    sweep.create_and_run_sweep(count=80)
    # sweep.run_sweep(sweep_id="existing-sweep-id", count=80)  # noqa: ERA001


if __name__ == "__main__":
    main()
