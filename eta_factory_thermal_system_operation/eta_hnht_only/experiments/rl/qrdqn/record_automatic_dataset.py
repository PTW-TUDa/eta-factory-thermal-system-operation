from __future__ import annotations

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_DAY = 24 * 60 * 60


def main() -> None:
    config_overwrite = {
        "paths": {
            "state_file_relpath": "experiments/rl/qrdqn/state_variables_automatic_dataset.csv",
        },
        "settings": {
            "sampling_time": 180,
            "episode_duration": SECONDS_PER_DAY * 7,
            "n_episodes_play": 64,
            "n_environments": 16,
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
            "use_random_time_slice": True,
            "plot_interval": 1,
            "environment": {
                "record_trajectory": True,
                "evaluate_rollouts": False,
                "consider_algorithm_permission": True,
            },
        },
    }

    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_overwrite,
        config_relpath="experiments/automatic",
    )
    experiment.play(series_name="qrdqn_automatic_dataset", run_name="collection")


if __name__ == "__main__":
    main()
