from __future__ import annotations

import logging
import os
import pathlib
import sys

from eta_ctrl.core import EtaCtrl

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
logger = logging.getLogger(__name__)


def main() -> None:
    root_path = pathlib.Path(__file__).parent
    if str(root_path) not in sys.path:
        sys.path.insert(0, str(root_path))

    os.environ["MAS_AGENTS_CONFIG_PATH"] = str((root_path / "config" / "eta_hnht_only_mas_agents_live.json").resolve())

    series_name = "eta_hnht_only_live_mas_final_cycle"
    run_name = "experiment_1"
    episode_duration = SECONDS_PER_HOUR * 6
    scenario_time_begin = "2026-01-01 00:00"
    scenario_time_end = "2026-01-03 12:00"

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
        config_name="eta_hnht_only_mas_live",
        config_overwrite=config_overwrite,
        config_relpath="config/",
    )
    experiment_live.play(series_name=series_name, run_name=run_name)


if __name__ == "__main__":
    main()
