from __future__ import annotations

from eta_ctrl.core import EtaCtrl
from eta_ctrl.util import log_add_filehandler

from eta_factory_thermal_system_operation.eta_heating_networks.paths import HEATING_NETWORKS_ROOT

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24

CONFIG_EXPERIMENT_PLAY = {
    "settings": {
        "scenario_time_begin": "2024-11-01 00:00",
        "scenario_time_end": "2025-12-01 00:00",
        "use_random_time_slice": False,
        "n_environments": 1,
        "n_episodes_play": 1,
        "episode_duration": SECONDS_PER_DAY * 1,  # 1 day
        "sampling_time": 180,  # 3 min
        "plot_interval": 1,
        "environment": {
            "consider_algorithm_permission": False,
        },
    },
}


def main() -> None:
    log_add_filehandler(filename=str(HEATING_NETWORKS_ROOT / "test.log"), level=1)
    experiment = EtaCtrl(
        root_path=HEATING_NETWORKS_ROOT,
        config_name="config",
        config_overwrite=CONFIG_EXPERIMENT_PLAY,
        config_relpath="experiments/automatic",
    )

    experiment.play(series_name="sim_automatic_control", run_name="experiment_1")


if __name__ == "__main__":
    main()
