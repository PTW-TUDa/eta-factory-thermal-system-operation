"""Preview the classic live demand/prices in simulation with an explicit IQL checkpoint."""

from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.iql_checkpoint import evaluate_iql_checkpoint
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput

CHECKPOINT_PATH = HNHT_ROOT / "results/iql_sweeps/iql_sweep_v2/012/training/step_150000.pt"
RUN_NAME = "classic_3_day_simulation"


def main() -> None:
    checkpoint = CHECKPOINT_PATH.resolve(strict=True)
    evaluate_iql_checkpoint(
        checkpoint,
        scenario_name="classic_3_day_simulation",
        results_relpath="results/iql_classic_3_day_agent_012",
        run_name=RUN_NAME,
        output=EvaluationOutput(plots=True, episode_csv=True),
    )


if __name__ == "__main__":
    main()
