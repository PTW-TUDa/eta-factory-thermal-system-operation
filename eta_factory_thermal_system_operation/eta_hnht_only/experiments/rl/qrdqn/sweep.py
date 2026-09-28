from __future__ import annotations

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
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
                "consider_algorithm_permission": False,
                "storage_initialization": {
                    "method": "fixed",
                    "temperature_unit": "degC",
                    "values": {
                        "buffer_upper": 60,
                        "buffer_mid": 50,
                        "buffer_lower": 45,
                        "vsi_upper": 65,
                        "vsi_mid": 55,
                        "vsi_lower": 53.5,
                    },
                },
            },
            "agent": {
                "device": "cuda",
            },
        },
    }

    sweeper = WandbSweep(
        root_path=HNHT_ROOT,
        ctrl_config_name="config",
        evaluation_runner=HNHTEvaluationRunner(),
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
