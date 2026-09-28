from __future__ import annotations

import torch as th
from eta_ctrl.common import LinearSchedule

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import HNHTEvaluationRunner
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.rl_utils.wandb_functions import WandbSweepMasked

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    # Path to a sweep config bundled in the repo (YAML)
    sweep_yaml = HNHT_ROOT / "experiments" / "rl" / "ppo" / "masked" / "sweeps" / "sweep_seed.yaml"

    config_experiment_1_learn = {
        "settings": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-30 00:00",
            "use_random_time_slice": True,
            "episode_duration": SECONDS_PER_DAY * 7,  # 7 days
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 9999,
            "agent": {
                "learning_rate": LinearSchedule(0.0004, 0.00002).value,
                "policy_kwargs": {"net_arch": [256, 128, 64], "activation_fn": th.nn.ReLU},
            },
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
            "environment": {
                "consider_algorithm_permission": False,
                "storage_initialization": {
                    "method": "uniform",
                    "temperature_unit": "degC",
                    "ranges": {
                        "buffer_upper": [60, 60],
                        "buffer_mid": [50, 50],
                        "buffer_lower": [45, 45],
                        "vsi_upper": [65, 65],
                        "vsi_mid": [55, 55],
                        "vsi_lower": [45, 55],
                    },
                },
            },
            "agent": {
                "learning_rate": LinearSchedule(0.0004, 0.00002).value,
                "policy_kwargs": {"net_arch": [256, 128, 64], "activation_fn": th.nn.ReLU},
            },
        },
    }

    sweeper = WandbSweepMasked(
        root_path=HNHT_ROOT,
        ctrl_config_name="config",
        evaluation_runner=HNHTEvaluationRunner(),
        ctrl_config_overwrite_learn=config_experiment_1_learn,
        ctrl_config_overwrite_play=config_experiment_1_play,
        sweep_config=sweep_yaml,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        relpath_config="experiments/rl/ppo/masked",
        series_name="aae_sweep_seed",
        tags=["aae", "sweep", "seed"],
    )

    # Create and run the sweep agent
    sweeper.create_sweep()
    # sweeper.run_sweep(sweep_id="", count=5)  # noqa: ERA001


if __name__ == "__main__":
    main()
