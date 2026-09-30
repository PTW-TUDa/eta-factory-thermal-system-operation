"""Evaluate the existing controller/checkpoint on the shared 14-day scenario."""

from eta_ctrl import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput


def main() -> None:
    evaluation = HNHTEvaluationRunner("single_14_day", output=EvaluationOutput(plots=False, episode_csv=True))
    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/rl/ppo/vanilla",
        config_overwrite=evaluation.config_overwrite(),
    )
    evaluation.evaluate(experiment, series_name="ppo_vanilla_experiment", run_name="experiment_1")


if __name__ == "__main__":
    main()
