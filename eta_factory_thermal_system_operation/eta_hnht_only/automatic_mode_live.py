from __future__ import annotations

import logging
import pathlib

from eta_ctrl.core import EtaCtrl

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
logger = logging.getLogger(__name__)


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    ## --- settings for every experiment --- ##

    series_name = "eta_hnht_only_live_xxx"
    run_name = "experiment_1"
    episode_duration = SECONDS_PER_DAY * 3  # 3 days

    ## --- start live env --- ##

    scenario_time_begin = "2026-01-01 00:00"  # start time of live scenario data
    scenario_time_end = "2026-01-04 23:00"

    config_overwrite = {
        "settings": {
            "scenario_time_begin": scenario_time_begin,
            "scenario_time_end": scenario_time_end,
            "episode_duration": episode_duration,
        },
        "environment_specific": {
            "scenario_time_begin": scenario_time_begin,
        },
    }

    experiment_live = EtaCtrl(
        root_path=root_path,
        config_name="eta_hnht_only_rulebased_live",
        config_overwrite=config_overwrite,
        config_relpath="config/",
    )

    experiment_live.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
