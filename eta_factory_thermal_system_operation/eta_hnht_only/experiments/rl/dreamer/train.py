from __future__ import annotations

import logging

from ray.air.integrations.wandb import WandbLoggerCallback

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.dreamer.runner import (
    run_dreamer_training,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

logger = logging.getLogger(__name__)


def main() -> None:
    config_overwrite = {
        "settings": {
            "scenario_time_begin": "2024-08-10 01:00",
            "scenario_time_end": "2025-08-20 00:00",
        },
    }

    series_name = "dreamer_experiment"
    run_name = "experiment_1"
    wandb_callback = WandbLoggerCallback(
        project="eta_hnht_only",
        entity="ETA-Research-Factory",
        group=series_name,
        name=run_name,
        tags=["dreamer", "model_based"],
        log_config=True,
        upload_checkpoints=False,
    )

    checkpoint_path = run_dreamer_training(
        root_path=HNHT_ROOT,
        config_name="config",
        config_relpath="experiments/rl/dreamer",
        config_overwrite=config_overwrite,
        series_name=series_name,
        run_name=run_name,
        callbacks=[wandb_callback],
    )
    logger.info("DreamerV3 checkpoint saved to %s", checkpoint_path)


if __name__ == "__main__":
    main()
