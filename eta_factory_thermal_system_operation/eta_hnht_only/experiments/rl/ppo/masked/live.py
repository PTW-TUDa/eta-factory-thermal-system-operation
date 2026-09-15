from __future__ import annotations

import logging

import torch as th

from eta_factory_thermal_system_operation.common.live_safety import live_system_confirmation
from eta_factory_thermal_system_operation.drl_utils.action_masks import MaskableEtaCtrl
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
logger = logging.getLogger(__name__)


def main() -> None:
    ## --- settings for every experiment --- ##

    series_name = "aae_sweep_selected_params_analytics2_001"
    run_name = "agent_live"
    episode_duration = SECONDS_PER_DAY * 3  # 3 days

    ## --- start live env --- ##

    scenario_time_begin = "2026-01-01 00:00"  # start time of live scenario data
    scenario_time_end = "2026-01-04 23:00"

    config_overwrite = {
        "setup": {
            "agent_package": "sb3_contrib.ppo_mask",
            "agent_class": "MaskablePPO",
            "policy_package": "sb3_contrib.ppo_mask",
            "policy_class": "MultiInputPolicy",
        },
        "settings": {
            "scenario_time_begin": scenario_time_begin,
            "scenario_time_end": scenario_time_end,
            "episode_duration": episode_duration,
        },
        "environment_specific": {
            "scenario_time_begin": scenario_time_begin,
        },
        "agent_specific": {  # all parameters which are not part of the sweep
            "gamma": 0.99,
            "n_steps": 64,
            "ent_coef": 0,
            "max_grad_norm": 2,
            "gae_lambda": 0.8,
            "batch_size": 256,
            "n_epochs": 20,
            "clip_range": 0.4,
            "vf_coef": 0.5,
            "policy_kwargs": {"net_arch": [256, 128, 64], "activation_fn": th.nn.ReLU},
        },
    }

    with live_system_confirmation():
        experiment_live = MaskableEtaCtrl(
            root_path=HNHT_ROOT,
            config_name="config_live",
            config_overwrite=config_overwrite,
            config_relpath="experiments/rl/ppo/vanilla",
        )

        experiment_live.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
