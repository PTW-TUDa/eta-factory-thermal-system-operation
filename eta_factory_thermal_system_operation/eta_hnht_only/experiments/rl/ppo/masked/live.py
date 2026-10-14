from __future__ import annotations

import logging

import torch as th

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import load_evaluation_scenario
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.live_utils.live_safety import live_system_confirmation
from eta_factory_thermal_system_operation.utils.rl_utils.action_masks import MaskableEtaCtrl

logger = logging.getLogger(__name__)


def main() -> None:
    ## --- settings for every experiment --- ##

    series_name = "aae_sweep_selected_params_analytics2_001"
    run_name = "agent_live"
    config_overwrite = load_evaluation_scenario("classic_3_day_live").config_overwrite()
    config_overwrite["setup"] = {
        "agent_import": "sb3_contrib.ppo_mask.MaskablePPO",
        "policy_import": "sb3_contrib.ppo_mask.MultiInputPolicy",
    }
    config_overwrite["settings"].update(
        {
            "agent": {  # all parameters which are not part of the sweep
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
    )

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
