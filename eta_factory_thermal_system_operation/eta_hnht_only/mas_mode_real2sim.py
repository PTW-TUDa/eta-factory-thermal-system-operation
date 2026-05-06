from __future__ import annotations

import pathlib

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.config_extractor_real2sim import (
    get_experiment_config_from_live_experiment,
)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    config_overwrite = get_experiment_config_from_live_experiment(root_path=root_path, result_folder="mas_live_run")

    experiment_1 = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_mas",
        config_overwrite=config_overwrite,
        config_relpath="config/",
    )

    experiment_1.play(series_name="mas_mode_live_sim", run_name="experiment_1")


if __name__ == "__main__":
    main()
