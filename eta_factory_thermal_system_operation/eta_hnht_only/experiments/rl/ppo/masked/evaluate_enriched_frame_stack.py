from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.action_masks import MaskableEtaCtrl

FRAME_STACK_SIZE = 4


def main() -> None:
    config_overwrite = {
        "setup": {
            "environment_import": (
                "eta_factory_thermal_system_operation.eta_hnht_only.environment.frame_stack."
                "FrameStackedHeatingNetworkHighTemperatureSim"
            ),
        },
        "paths": {
            "state_file_relpath": "experiments/rl/ppo/masked/state_variables_enriched.csv",
        },
        "settings": {
            "environment": {"frame_stack_size": FRAME_STACK_SIZE},
        },
    }

    evaluation = HNHTEvaluationRunner("single_14_day")
    experiment = MaskableEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=evaluation.config_overwrite(config_overwrite),
        config_relpath="experiments/rl/ppo/masked",
    )

    evaluation.evaluate(
        experiment,
        series_name=f"ppo_mask_enriched_frame_stack_{FRAME_STACK_SIZE}",
        run_name="experiment_1",
    )


if __name__ == "__main__":
    main()
