from __future__ import annotations

import pathlib

from eta_factory_thermal_system_operation.drl_utils.wandb_functions import WandbSweep

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    # Path to a sweep config bundled in the repo (YAML)
    sweep_yaml = root_path / "sweep_config" / "sweep_example.yaml"

    config_experiment_1_learn = {
        "settings": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-30 00:00",
            "use_random_time_slice": True,
            "n_environments": 1,
            "n_episodes_learn": 1,
            "episode_duration": SECONDS_PER_DAY * 14,  # 14 days
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 9999,
        },
    }

    config_experiment_1_play = {
        "settings": {
            "scenario_time_begin": "2025-09-01 01:00",
            "scenario_time_end": "2025-12-01 00:00",
            "use_random_time_slice": False,
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 90,  # 90 days
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 1,
        },
        "environment_specific": {
            "save_wandb_summary_on_render": True,
            "consider_algorithm_permission": False,
            "buffer_storage_upper_init_range": [60, 60],
            "buffer_storage_mid_init_range": [50, 50],
            "buffer_storage_lower_init_range": [45, 45],
            "vsi_storage_upper_init_range": [65, 65],
            "vsi_storage_mid_init_range": [55, 55],
            "vsi_storage_lower_init_range": [45, 55],
        },
    }

    sweeper = WandbSweep(
        root_path=root_path,
        ctrl_config_name="eta_hnht_only_ppo",
        ctrl_config_overwrite_learn=config_experiment_1_learn,
        ctrl_config_overwrite_play=config_experiment_1_play,
        sweep_config=sweep_yaml,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        series_name="aae_sweep_3",
        tags=["aae", "sweep"],
    )

    # Create and run the sweep agent
    sweeper.create_and_run_sweep(count=20)


if __name__ == "__main__":
    main()
