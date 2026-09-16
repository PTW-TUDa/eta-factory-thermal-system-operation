from __future__ import annotations

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.common.live_safety import live_system_confirmation
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT


def main() -> None:
    ## --- settings for every experiment --- ##

    series_name = "eta_hnht_only_live_ICAE_study_noCHP2"
    run_name = "baseline_for_v6_noCHP2"

    ## --- start live env --- ##

    scenario_time_begin = "2026-01-01 00:00"  # start time of live scenario data
    scenario_time_end = "2026-01-04 23:00"

    config_overwrite = {
        "settings": {
            "scenario_time_begin": scenario_time_begin,
            "scenario_time_end": scenario_time_end,
            "environment": {
                "scenario_time_begin": scenario_time_begin,
            },
        },
    }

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
