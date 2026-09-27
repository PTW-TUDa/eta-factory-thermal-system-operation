"""Evaluate the existing controller/checkpoint on the shared 14-day scenario."""

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput
from eta_factory_thermal_system_operation.utils.rl_utils.action_masks import MaskableEtaCtrl


def main() -> None:
    evaluation = HNHTEvaluationRunner("single_14_day", output=EvaluationOutput(plots=False, episode_csv=True))
    experiment = MaskableEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/rl/ppo/masked",
        config_overwrite=evaluation.config_overwrite(),
    )
    evaluation.evaluate(experiment, series_name="ppo_mask", run_name="experiment_1")


if __name__ == "__main__":
    main()
