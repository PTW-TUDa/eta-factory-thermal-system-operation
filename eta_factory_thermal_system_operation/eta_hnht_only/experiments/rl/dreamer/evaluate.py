from __future__ import annotations

import logging

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.dreamer.runner import (
    run_dreamer_evaluation,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_HOUR = 60 * 60
SECONDS_PER_DAY = SECONDS_PER_HOUR * 24
logger = logging.getLogger(__name__)


def main() -> None:
    config_overwrite = {
        "settings": {
            "scenario_time_begin": "2025-09-26 00:00",
            "scenario_time_end": "2025-12-01 00:00",
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 14,
            "plot_interval": 1,
            "use_random_time_slice": False,
        },
        "environment_specific": {
            "consider_algorithm_permission": False,
            "buffer_storage_upper_init_range": [60, 60],
            "buffer_storage_mid_init_range": [50, 50],
            "buffer_storage_lower_init_range": [45, 45],
            "vsi_storage_upper_init_range": [65, 65],
            "vsi_storage_mid_init_range": [55, 55],
            "vsi_storage_lower_init_range": [53.5, 53.5],
        },
    }

    result = run_dreamer_evaluation(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/rl/dreamer",
        config_overwrite=config_overwrite,
        series_name="dreamer_experiment",
        run_name="experiment_1",
    )
    logger.info("DreamerV3 episode returns: %s", result.episode_returns)
    logger.info("DreamerV3 episode lengths: %s", result.episode_lengths)


if __name__ == "__main__":
    main()
