from __future__ import annotations

import pathlib

from eta_ctrl.core import EtaCtrl

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    config_experiment = {
        "setup": {"agent_import": "controller.debugging_controller.RuleBasedController"},
        "paths": {"state_relpath": "environment/state_variables/StateVar_RuleBasedController.csv"},
        "settings": {
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 1,
            "plot_interval": 1,
        },
        "environment_specific": {"action_space_map": "RuleBasedActionMap"},
    }

    experiment = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_rulebased",
        config_overwrite=config_experiment,
        config_relpath="config/",
    )

    experiment.play(series_name="eta_hnht_only_sim_rule_based", run_name="experiment_1")


if __name__ == "__main__":
    main()
