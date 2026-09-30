from __future__ import annotations

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT


def main() -> None:
    config_overwrite = {
        "settings": {
            "agent": {
                "learning_starts": 0,  # start learning immediately with the preloaded buffer
                "exploration_initial_eps": 0.3,
                "exploration_fraction": 0.02,
                "gradient_steps": 4,
            },
        },
    }

    evaluation = HNHTEvaluationRunner("single_14_day")
    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=evaluation.config_overwrite(config_overwrite),
        config_relpath="experiments/rl/qrdqn",
    )

    experiment.config.settings.agent.pop("policy_kwargs", None)

    evaluation.evaluate(experiment, series_name="qrdqn_buffer_init", run_name="experiment_1")


if __name__ == "__main__":
    main()
