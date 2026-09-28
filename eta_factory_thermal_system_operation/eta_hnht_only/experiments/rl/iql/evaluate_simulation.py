"""Evaluate an IQL checkpoint using the shared scenario evaluator."""

from __future__ import annotations

import logging

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput
from eta_factory_thermal_system_operation.utils.rl_utils.iql.eta_ctrl_adapter import IQLEtaCtrl


def main() -> None:
    """Evaluate one checkpoint on the selected simulation scenario."""
    logging.basicConfig(level=logging.INFO)
    evaluation = HNHTEvaluationRunner("single_14_day", output=EvaluationOutput(plots=False, episode_csv=True))
    experiment = IQLEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/rl/iql",
        config_overwrite=evaluation.config_overwrite(),
        checkpoint_path=HNHT_ROOT / "results/iql_training/model_real_world.pt",
    )
    evaluation.evaluate(experiment, series_name="iql_real_world_14day", run_name="model_real_world")


if __name__ == "__main__":
    main()
