from __future__ import annotations

import logging

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import load_evaluation_scenario
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.live_utils.live_safety import live_system_confirmation

logger = logging.getLogger(__name__)


def main() -> None:
    ## --- settings for every experiment --- ##

    series_name = "eta_hnht_only_live_xxx"
    run_name = "experiment_1"
    config_overwrite = load_evaluation_scenario("classic_3_day_live").config_overwrite()

    with live_system_confirmation():
        experiment_live = EtaCtrl(
            root_path=HNHT_ROOT,
            config_name="config_live",
            config_overwrite=config_overwrite,
            config_relpath="experiments/automatic",
        )

        experiment_live.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
