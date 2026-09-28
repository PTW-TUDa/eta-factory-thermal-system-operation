"""Evaluate an offline IQL checkpoint in an HNHT simulation scenario."""

from __future__ import annotations

from pathlib import Path

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput
from eta_factory_thermal_system_operation.utils.rl_utils.iql.eta_ctrl_adapter import IQLEtaCtrl


def evaluate_iql_checkpoint(
    checkpoint_path: Path,
    *,
    scenario_name: str,
    results_relpath: str,
    run_name: str,
    output: EvaluationOutput,
) -> dict[str, float]:
    """Save the complete evaluation locally and return its mean KPIs."""
    evaluation = HNHTEvaluationRunner(scenario_name, output=output)
    experiment = IQLEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/rl/iql",
        checkpoint_path=checkpoint_path,
        config_overwrite=evaluation.config_overwrite({"paths": {"results_relpath": results_relpath}}),
    )
    result = evaluation.evaluate(experiment, series_name="evaluation", run_name=run_name)
    return {f"eval/{name}": summary.mean for name, summary in result.summary.items() if summary.mean is not None}
