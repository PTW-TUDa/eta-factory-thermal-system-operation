from __future__ import annotations

import pathlib

import torch as th
from eta_ctrl.common import LinearSchedule
from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.drl_utils.wandb_functions import EtaCtrlWandbCallback

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    ##################
    #                #
    #    TRAINING    #
    #                #
    ##################

    config = {
        "setup": {
            "agent_package": "sb3_contrib.ppo_mask",
            "agent_class": "MaskablePPO",
            "policy_package": "sb3_contrib.ppo_mask",
            "policy_class": "MultiInputPolicy",
        },
        "settings": {
            "n_environments": 1,
            "n_episodes_learn": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 7,  # 7 days,
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 1,
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-30 00:00",
        },
        "environment_specific": {},
        "agent_specific": {
            "gamma": 0.99,
            "n_steps": 512,
            "ent_coef": 0.02,
            "learning_rate": LinearSchedule(0.0002, 0.00002).value,
            "vf_coef": 0.8,
            "max_grad_norm": 0.5,
            "gae_lambda": 0.8,
            "batch_size": 2048,
            "n_epochs": 20,
            "clip_range": 0.3,
            "verbose": 1,
            "policy_kwargs": {"net_arch": [500, 400, 300], "activation_fn": th.nn.ReLU},
        },
    }

    experiment_1 = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config,
        config_relpath="config/",
    )

    series_name = "ppo_mask"
    run_name = "experiment_1"

    wandbcallback = EtaCtrlWandbCallback(
        config=experiment_1.config,
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        series_name=series_name,
        run_name=run_name,
        tags=["test"],
    )

    experiment_1.learn(series_name=series_name, run_name=run_name, callbacks=wandbcallback)

    ##################
    #                #
    #   EXECUTING    #
    #                #
    ##################

    config = {
        "setup": {
            "agent_package": "sb3_contrib.ppo_mask",
            "agent_class": "MaskablePPO",
            "policy_package": "sb3_contrib.ppo_mask",
            "policy_class": "MultiInputPolicy",
        },
        "settings": {
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 3,
            "sampling_time": 60 * 3,  # 3 min
            "plot_interval": 1,
            "scenario_time_begin": "2026-01-01 00:00",
            "scenario_time_end": "2026-01-04 23:54",
            "use_random_time_slice": False,
        },
        "environment_specific": {
            "scenario_files": [
                {
                    "path": "ETAFactory_HNHT_ScenarioData_LiveScenario.csv",
                    "interpolation_method": "ffill",
                    "time_conversion_str": "%Y-%m-%d %H:%M:%S",
                    "scale_factors": {},
                }
            ],
            "consider_algorithm_permission": False,
            "buffer_storage_upper_init_range": [60, 60],
            "buffer_storage_mid_init_range": [50, 50],
            "buffer_storage_lower_init_range": [45, 45],
            "vsi_storage_upper_init_range": [70, 70],
            "vsi_storage_mid_init_range": [60, 60],
            "vsi_storage_lower_init_range": [45, 45],
        },
        "agent_specific": {
            "gamma": 0.99,
            "n_steps": 512,
            "ent_coef": 0.02,
            "learning_rate": LinearSchedule(0.0002, 0.00002).value,
            "vf_coef": 0.8,
            "max_grad_norm": 0.5,
            "gae_lambda": 0.8,
            "batch_size": 2048,
            "n_epochs": 20,
            "clip_range": 0.3,
            "verbose": 1,
            "policy_kwargs": {"net_arch": [500, 400, 300], "activation_fn": th.nn.ReLU},
        },
    }

    experiment_1 = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_ppo",
        config_overwrite=config,
        config_relpath="config/",
    )

    series_name = "ppo_mask_seed123_new_reward"
    run_name = "experiment_1_play"

    experiment_1.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
