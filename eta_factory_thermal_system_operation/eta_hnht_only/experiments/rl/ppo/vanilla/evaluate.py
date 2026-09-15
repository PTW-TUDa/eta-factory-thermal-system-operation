from __future__ import annotations

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    ##################
    #                #
    #    TRAINING    #
    #                #
    ##################

    config = {
        "settings": {
            "scenario_time_begin": "2025-09-26 00:00",
            "scenario_time_end": "2025-12-01 00:00",
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 14,  # 14 days
            "plot_interval": 1,
            "use_random_time_slice": False,
            "environment": {
                "consider_algorithm_permission": False,
                "buffer_storage_upper_init_range": [60, 60],
                "buffer_storage_mid_init_range": [50, 50],
                "buffer_storage_lower_init_range": [45, 45],
                "vsi_storage_upper_init_range": [65, 65],
                "vsi_storage_mid_init_range": [55, 55],
                "vsi_storage_lower_init_range": [53.5, 53.5],
            },
            "agent": {},
        },
    }

    experiment_1 = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config,
        config_relpath="experiments/rl/ppo/vanilla",
    )

    series_name = "ppo_vanilla_experiment"
    run_name = "experiment_1"

    experiment_1.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
