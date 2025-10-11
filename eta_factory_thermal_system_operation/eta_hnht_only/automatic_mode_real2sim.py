from __future__ import annotations

import pathlib

from eta_utility.eta_x import ETAx

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.config_extractor_real2sim import (
    get_experiment_config_from_live_experiment,
)
from eta_utility import get_logger

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    get_logger()
    root_path = pathlib.Path(__file__).parent

    config_overwrite = get_experiment_config_from_live_experiment(
        root_path=root_path, result_folder="eta_hnht_only_live_20251002"
    )

    config_overwrite["environment_specific"]["fmu_parameters_path"] = (
        "eta_factory_thermal_system_operation/eta_hnht_only/results/parameter_identification_20250916_new_fmu/results_experiment_1.json"
    )

    experiment_1 = ETAx(
        root_path=root_path,
        config_name="eta_hnht_only_rulebased",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    experiment_1.play("eta_hnht_only_live_20251002_sim_new_fmu_identified_1", "experiment_1")


if __name__ == "__main__":
    main()
