from __future__ import annotations

import logging

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
logger = logging.getLogger(__name__)


def main() -> None:
    ## --- settings for every experiment --- ##

    series_name = "eta_hnht_only_live_ICAE_study_noCHP2"
    run_name = "baseline_for_v5_noCHP2/6_noCHP2"

    ## --- start live env --- ##

    experiment_live = EtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config_live",
        config_relpath="experiments/automatic",
    )

    experiment_live.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
