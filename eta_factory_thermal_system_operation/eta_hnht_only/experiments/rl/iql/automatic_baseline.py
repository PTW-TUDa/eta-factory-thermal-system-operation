"""Evaluate automatic control alongside the IQL sweep in a standalone W&B run.

Run this module with Poetry from the repository root. It uses sequential_14_day
and saves episode results under results/iql_automatic_baseline before uploading.
The baseline is logged at trainer/step=0 because it has no optimizer updates.
"""

from eta_ctrl import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.iql_checkpoint import (
    EVALUATION_PREFIXES,
    OBJECTIVE_METRIC,
    categorize_iql_metrics,
)
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import EvaluationResult
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput
from eta_factory_thermal_system_operation.utils.evaluation_utils.wandb_reporting import WandbEvaluationCallback


class AutomaticBaselineWandbCallback(WandbEvaluationCallback):
    """Upload episode details and the same aggregate metric names as the IQL sweep."""

    def _upload(self, result: EvaluationResult) -> None:
        super()._upload(result)
        self.run.config.update({"controller": "automatic", "baseline": True}, allow_val_change=True)
        self.run.define_metric("trainer/step")
        for prefix in EVALUATION_PREFIXES:
            self.run.define_metric(f"{prefix}/*", step_metric="trainer/step")
        metrics = categorize_iql_metrics({name: summary.mean for name, summary in result.summary.items()})
        if OBJECTIVE_METRIC in metrics:
            metrics["eval_primary/best_reward_total"] = metrics[OBJECTIVE_METRIC]
        self.run.log({"trainer/step": 0, **metrics})
        self.run.summary.update(metrics)


def main() -> None:
    """Run the automatic controller on the sweep scenario and upload a baseline run."""
    scenario_name = "sequential_14_day"
    series_name = "iql_automatic_baseline"
    evaluation = HNHTEvaluationRunner(scenario_name, output=EvaluationOutput(plots=False, episode_csv=False))
    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/automatic",
        config_overwrite=evaluation.config_overwrite(),
    )
    evaluation.evaluate(
        experiment,
        series_name=series_name,
        run_name=scenario_name,
        callbacks=[
            AutomaticBaselineWandbCallback(
                project="iql_hnht_only",
                entity="ETA-Research-Factory",
                series_name=series_name,
                run_name=scenario_name,
                tags=["baseline", "automatic", scenario_name],
            )
        ],
    )


if __name__ == "__main__":
    main()
