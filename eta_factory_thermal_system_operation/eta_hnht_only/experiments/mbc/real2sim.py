from __future__ import annotations

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.config_extractor_real2sim import (
    get_experiment_config_from_live_experiment,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    config_overwrite = get_experiment_config_from_live_experiment(root_path=HNHT_ROOT, result_folder="mbc_live_run")

    experiment_1 = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=config_overwrite,
        config_relpath="experiments/mbc",
    )

    experiment_1.play(series_name="mbc_mode_live_sim", run_name="experiment_1")


if __name__ == "__main__":
    main()
