from __future__ import annotations

import pathlib

import torch as th
from eta_ctrl.common import LinearSchedule

from eta_factory_thermal_system_operation.drl_utils.wandb_functions import WandbSweepMasked

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    # Path to a sweep config bundled in the repo (YAML)
    sweep_yaml = root_path / "sweep_config" / "sweep_selected_params.yaml"

    config_experiment_1_learn = {
        "setup": {
            "agent_package": "sb3_contrib.ppo_mask",
            "agent_class": "MaskablePPO",
            "policy_package": "sb3_contrib.ppo_mask",
            "policy_class": "MultiInputPolicy",
        },
        "settings": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-30 00:00",
            "use_random_time_slice": True,
            "episode_duration": SECONDS_PER_DAY * 7,  # 7 days
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 9999,
        },  # n_environments and n_episodes_learn are set via sweep config
        "agent_specific": {  # all parameters which are not part of the sweep
            "vf_coef": 0.5,
            "learning_rate": LinearSchedule(0.0004, 0.00002).value,
            "policy_kwargs": {"net_arch": [256, 128, 64], "activation_fn": th.nn.ReLU},
        },
    }

    config_experiment_1_play = {
        "setup": {
            "agent_package": "sb3_contrib.ppo_mask",
            "agent_class": "MaskablePPO",
            "policy_package": "sb3_contrib.ppo_mask",
            "policy_class": "MultiInputPolicy",
        },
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
        "agent_specific": {  # all parameters which are not part of the sweep
            "vf_coef": 0.5,
            "learning_rate": LinearSchedule(0.0004, 0.00002).value,
            "policy_kwargs": {"net_arch": [256, 128, 64], "activation_fn": th.nn.ReLU},
        },
    }

    sweeper = WandbSweepMasked(
        root_path=root_path,
        ctrl_config_name="eta_hnht_only_ppo",
        ctrl_config_overwrite_learn=config_experiment_1_learn,
        ctrl_config_overwrite_play=config_experiment_1_play,
        sweep_config=sweep_yaml,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        series_name="aae_sweep_selected_params",
        tags=["aae", "sweep"],
    )

    # Create and run the sweep agent
    sweeper.create_sweep()
    # sweeper.run_sweep(sweep_id="", count=5)  # noqa: ERA001


if __name__ == "__main__":
    main()
