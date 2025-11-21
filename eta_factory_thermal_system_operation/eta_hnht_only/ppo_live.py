from __future__ import annotations

import logging
import pathlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from eta_utility.eta_x import ETAx

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
logger = logging.getLogger(__name__)


def main() -> None:
    root_path = pathlib.Path(__file__).parent

    ## --- settings for every experiment --- ##

    series_name = "EISKIG_agent_baseline"
    run_name = "experiment_1_live_play"
    episode_duration = SECONDS_PER_MINUTE * 3  # 3 minutes
    bheatingmodeactivated = True  # define if heating mode is activated during live experiment (summer/winter)

    ## --- start live env --- ##

    scenario_time_begin = datetime.now(ZoneInfo("Europe/Berlin"))
    scenario_time_end = scenario_time_begin + timedelta(seconds=episode_duration)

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
        config_name="eta_hnht_only_ppo_live",
        config_overwrite=config_overwrite,
        relpath_config="config/",
    )

    logger.info("Starting Episode from: %s to %s", scenario_time_begin, scenario_time_end)

    experiment_live.play(series_name, run_name)


if __name__ == "__main__":
    main()
