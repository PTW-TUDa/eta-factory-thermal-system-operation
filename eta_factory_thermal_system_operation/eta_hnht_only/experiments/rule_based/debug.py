from __future__ import annotations

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    config_experiment = {
        "settings": {
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 1,
            "plot_interval": 1,
        },
    }

    experiment = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_experiment,
        config_relpath="experiments/rule_based",
    )

    experiment.play(series_name="eta_hnht_only_sim_rule_based", run_name="experiment_1")


if __name__ == "__main__":
    main()
