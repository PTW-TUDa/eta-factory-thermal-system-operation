"""Evaluate the automatic controller on a named HNHT simulation scenario."""

from eta_ctrl import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput


def main() -> None:
    """
    Run automatic control and optionally upload episode KPIs to W&B.
    """
    evaluation = HNHTEvaluationRunner("randomized_14_day", output=EvaluationOutput(plots=False, episode_csv=True))
    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/automatic",
        config_overwrite=evaluation.config_overwrite(),
    )
    evaluation.evaluate(experiment, series_name="automatic_evaluation", run_name="experiment_2")


if __name__ == "__main__":
    main()
