from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.wandb_functions import WandbSweep

SECONDS_PER_DAY = 24 * 60 * 60
N_SWEEP_RUNS = 10


def main() -> None:
    sweep_yaml = HNHT_ROOT / "experiments" / "rl" / "qrdqn" / "sweeps" / "sweep.yaml"

    config_learn = {
        "settings": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
            "agent": {
                "device": "cuda",
            },
        },
    }

    # Keep this identical to the shared deterministic 14-day benchmark.
    config_evaluate = {
        "settings": {
            "scenario_time_begin": "2025-09-26 00:00",
            "scenario_time_end": "2025-12-01 00:00",
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 14,
            "plot_interval": 1,
            "use_random_time_slice": False,
            "environment": {
                "save_wandb_summary_on_render": True,
                "consider_algorithm_permission": False,
                "buffer_storage_upper_init_range": [60, 60],
                "buffer_storage_mid_init_range": [50, 50],
                "buffer_storage_lower_init_range": [45, 45],
                "vsi_storage_upper_init_range": [65, 65],
                "vsi_storage_mid_init_range": [55, 55],
                "vsi_storage_lower_init_range": [53.5, 53.5],
            },
            "agent": {
                "device": "cuda",
            },
        },
    }

    sweeper = WandbSweep(
        root_path=HNHT_ROOT,
        ctrl_config_name="config",
        ctrl_config_overwrite_learn=config_learn,
        ctrl_config_overwrite_play=config_evaluate,
        sweep_config=sweep_yaml,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        relpath_config="experiments/rl/qrdqn",
        series_name="qrdqn_sweep",
        tags=["qrdqn", "off-policy", "sweep"],
        hyperparameter_naming=False,
    )
    sweeper.create_and_run_sweep(count=N_SWEEP_RUNS)


if __name__ == "__main__":
    main()
