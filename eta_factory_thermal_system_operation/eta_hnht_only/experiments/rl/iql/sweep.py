from __future__ import annotations

from pathlib import Path

import matplotlib

# W&B runs sweep trials in a worker thread; avoid initializing Tkinter there.
matplotlib.use("Agg")

from eta_factory_thermal_system_operation.agents.offline_rl.iql.sweep_runner import IQLSweepRunner, WandbDestination
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.iql_checkpoint import (
    EVALUATION_PREFIXES,
    OBJECTIVE_METRIC,
    evaluate_iql_checkpoint,
)
from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql import IQL_ROOT
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.paths import WANDB_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput


def evaluate_sweep_checkpoint(checkpoint_path: Path, trial_results: Path, step: int) -> dict[str, float]:
    """Evaluate a sweep checkpoint on 21 sequential 14-day HNHT windows with randomized plant parameters."""
    return evaluate_iql_checkpoint(
        checkpoint_path,
        scenario_name="sequential_14_day",
        results_relpath=trial_results.relative_to(HNHT_ROOT).as_posix(),
        run_name=f"step_{step:06d}",
        output=EvaluationOutput(plots=False, episode_csv=False),
    )


def main() -> None:
    """Run an IQL random-search sweep; all sampled and fixed settings are in sweeps/sweep.yaml."""

    sweep = IQLSweepRunner(
        dataset_path=IQL_ROOT / "data_sources" / "real_world" / "data" / "04_eneffco_dataset.npz",
        sweep_config_path=IQL_ROOT / "sweeps" / "sweep.yaml",
        results_root=HNHT_ROOT / "results" / "iql_sweeps",
        sweep_name="iql_sweep_v1",
        wandb_destination=WandbDestination(
            project="iql_hnht_only", entity="ETA-Research-Factory", directory=WANDB_ROOT
        ),
        evaluate_checkpoint=evaluate_sweep_checkpoint,
        evaluation_interval=50_000,
        objective_metric=OBJECTIVE_METRIC,
        evaluation_prefixes=EVALUATION_PREFIXES,
    )
    sweep.create_and_run_sweep(count=20)
    # sweep.run_sweep(sweep_id="existing-sweep-id", count=80)  # noqa: ERA001


if __name__ == "__main__":
    main()
