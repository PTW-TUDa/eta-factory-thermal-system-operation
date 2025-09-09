from __future__ import annotations

import pathlib

from eta_utility import get_logger
from eta_utility.eta_x import ETAx

from eta_factory_thermal_system_operation.eta_hnht_only.common.config_extractor_real2sim import (
    get_experiment_config_from_live_experiment,
)

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24


def main() -> None:
    get_logger()
    root_path = pathlib.Path(__file__).parent

    config_overwrite = get_experiment_config_from_live_experiment(
        root_path=root_path, result_folder="eta_hnht_only_live_20250731"
    )

    # config_overwrite["environment_specific"]["fmu_parameters_path"] = (
    #     "eta_factory_thermal_system_operation/eta_hnht_only/results/parameter_identification_20250905/
    # fmu_params_identified_experiment_2.json"
    # )  # noqa: ERA001, RUF100

    experiment_1 = ETAx(
        root_path=root_path,
        config_name="eta_hnht_only_rulebased",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    experiment_1.play("eta_hnht_only_live_20250731_sim", "experiment_1")
    # experiment_1.play("eta_hnht_only_live_20250905_sim_identified", "experiment_1")  # noqa: ERA001


if __name__ == "__main__":
    main()
