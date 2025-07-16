from __future__ import annotations

import logging
import pathlib
import warnings
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from eta_utility.eta_x import ETAx

warnings.filterwarnings("error")

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
logger = logging.getLogger(__name__)


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    ## --- settings for every experiment --- ##

    series_name = "eta_hnht_only_live_20250716"
    run_name = "experiment_1"
    episode_duration = SECONDS_PER_MINUTE * 1  # 1 minute
    bheatingmodeactivated = False  # define if heating mode is activated during live experiment (summer/winter)

    ## --- start live env --- ##

    scenario_time_begin = datetime.now(ZoneInfo("Europe/Berlin"))
    scenario_time_end = scenario_time_begin + timedelta(seconds=episode_duration)
    scenario_time_begin = scenario_time_begin.strftime("%Y-%m-%d %H:%M")
    scenario_time_end = scenario_time_end.strftime("%Y-%m-%d %H:%M")

    config_overwrite = {
        "settings": {"episode_duration": episode_duration},
        "environment_specific": {
            "scenario_time_begin": scenario_time_begin,
            "scenario_time_end": scenario_time_end,
            "bheatingmodeactivated": bheatingmodeactivated,
        },
    }

    experiment_live = ETAx(
        root_path,
        config_name="eta_hnht_only_rulebased_live",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    logger.info("Starting Episode from: %s to %s", scenario_time_begin, scenario_time_end)

    experiment_live.play(series_name, run_name)


if __name__ == "__main__":
    main()
