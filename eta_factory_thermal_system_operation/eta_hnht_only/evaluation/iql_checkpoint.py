"""Evaluate an offline IQL checkpoint in an HNHT simulation scenario."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from eta_factory_thermal_system_operation.agents.offline_rl.iql.policy import IQLEtaCtrl
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput

# Metric groups produced by categorize_iql_metrics, plotted against trainer/step in W&B.
EVALUATION_PREFIXES = ("eval_primary", "eval_reward", "eval_secondary")
# reward_total is the sum of all reward-calculation cost terms: positive costs, lower is better.
OBJECTIVE_METRIC = "eval_primary/reward_total"
PRIMARY_METRICS = {
    "wear_and_tear/chp_mean_runtime": "chp_mean_runtime",
    "security_of_supply/rmse": "rmse",
    "security_of_supply/exceeded_temperature_limits_abs": "exceeded_temperature_limits_abs",
    "energy_efficiency/overall_energy_efficiency": "overall_energy_efficiency",
    "costs/costs_of_thermal_energy": "costs_of_thermal_energy",
    "CO2_emissions/CO2_of_thermal_energy": "CO2_of_thermal_energy",
}


def categorize_iql_metrics(means: Mapping[str, float | None]) -> dict[str, float]:
    """Group checkpoint means for the IQL W&B dashboard and sweep."""
    categorized = {}
    for name, mean_value in means.items():
        # Keep the key so the callback clears an earlier checkpoint's value.
        value = float("nan") if mean_value is None else mean_value
        if name == "reward_total":
            categorized["eval_primary/reward_total"] = value
            categorized["eval_reward/reward_total"] = value
        elif name.startswith("reward_"):
            categorized[f"eval_reward/{name}"] = value
        elif name in PRIMARY_METRICS:
            categorized[f"eval_primary/{PRIMARY_METRICS[name]}"] = value
        else:
            categorized[f"eval_secondary/{name}"] = value
    return categorized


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
    return categorize_iql_metrics({name: summary.mean for name, summary in result.summary.items()})
