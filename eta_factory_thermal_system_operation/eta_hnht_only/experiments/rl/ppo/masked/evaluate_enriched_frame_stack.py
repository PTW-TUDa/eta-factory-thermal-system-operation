from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.action_masks import MaskableEtaCtrl

SECONDS_PER_DAY = 24 * 60 * 60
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
            "scenario_time_begin": "2025-09-26 00:00",
            "scenario_time_end": "2025-12-01 00:00",
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 14,
            "plot_interval": 1,
            "use_random_time_slice": False,
            "environment": {
                "frame_stack_size": FRAME_STACK_SIZE,
                "consider_algorithm_permission": False,
                "buffer_storage_upper_init_range": [60, 60],
                "buffer_storage_mid_init_range": [50, 50],
                "buffer_storage_lower_init_range": [45, 45],
                "vsi_storage_upper_init_range": [65, 65],
                "vsi_storage_mid_init_range": [55, 55],
                "vsi_storage_lower_init_range": [53.5, 53.5],
            },
        },
    }

    experiment = MaskableEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_overwrite,
        config_relpath="experiments/rl/ppo/masked",
    )

    experiment.play(
        series_name=f"ppo_mask_enriched_frame_stack_{FRAME_STACK_SIZE}",
        run_name="experiment_1",
    )


if __name__ == "__main__":
    main()
