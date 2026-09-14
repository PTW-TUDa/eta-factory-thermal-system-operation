from __future__ import annotations

import logging

from eta_ctrl import EtaCtrl, log_add_filehandler

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

logging.getLogger("gurobipy").propagate = False

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    """
    This is the main function to run the HNHT optimization using model predictive control (MPC)
    """
    # add a logging file tracking everything
    log_add_filehandler(filename="output.log")

    # build experiment
    config_experiment_sim = {
        "setup": {
            # simulation environment, for live choose live environment
            "environment_import": (
                "eta_factory_thermal_system_operation."
                "eta_hnht_only.environment.eta_hnht_only_sim."
                "HeatingNetworkHighTemperature"
            ),
        },
        "settings": {
            "scenario_time_begin": "2026-01-01 06:00",
            "scenario_time_end": "2026-01-05 00:00",
            "use_random_time_slice": False,
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": 100 * 300,  # 100 timesteps
            "sampling_time": 60 * 5,  # 5 minutes
            "plot_interval": 1,
            "prediction_horizon": 86400,
            "agent": {
                "solver_options": {"MIPGap": 0.01, "TimeLimit": 600, "MIPGapAbs": 0.01, "MIPFocus": 2},
                "model_parameters": {"number_timesteps_per_timedelta": [20, 20, 20]},
            },
            "environment": {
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

    experiment_1 = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_experiment_sim,
        config_relpath="experiments/mpc",
    )

    # run experiment
    experiment_1.play(series_name="mpc_mode_evaluate_timestep", run_name="60_timesteps_continous_switch")


if __name__ == "__main__":
    main()
