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
        "setup": {
            "environment_import": "environment.eta_hnht_only_sim.HeatingNetworkHighTemperature",
        },
        "paths": {"relpath_state": "environment/state_variables/StateVar_DRL.json"},
        "settings": {
            "n_environments": 1,
            "n_episodes_learn": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 1,  # 1 day,
            "sampling_time": 60 * 5,  # 5 min
            "plot_interval": 9999,
        },
    }

    config_experiment_1_play = {
        "setup": {
            "environment_import": "environment.eta_hnht_only_sim.HeatingNetworkHighTemperature",
        },
        "paths": {"relpath_state": "environment/state_variables/StateVar_DRL.json"},
        "settings": {
            "n_environments": 1,
            "n_episodes_learn": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 1,  # 7 days,
            "sampling_time": 60 * 5,  # 5 min
            "plot_interval": 9999,
        },
    }

    sweeper = WandbSweep(
        root_path=root_path,
        ctrl_config_name="eta_hnht_only_ppo",
        ctrl_config_overwrite_learn=config_experiment_1_learn,
        ctrl_config_overwrite_play=config_experiment_1_play,
        sweep_config=sweep_yaml,
        project="eta_hnht_only",
        entity="ETA-Fabrik",
        series_name="test_sweep5",
        tags=["test"],
    )

    # Create and run the sweep agent
    sweeper.create_and_run_sweep(count=2)


if __name__ == "__main__":
    main()
