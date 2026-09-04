from __future__ import annotations

import logging

from eta_factory_thermal_system_operation.eta_hnht_only.experiments.rl.iql.simulation_evaluation import (
    IQLEtaCtrl,
    evaluate_iql,
    evaluation_config,
    flatten_metrics,
)
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

__all__ = ["IQLEtaCtrl", "evaluate_iql", "evaluation_config", "flatten_metrics"]


def main() -> None:
    """Evaluate the selected checkpoint on the 14-day simulation scenario."""

    checkpoint_path = HNHT_ROOT / "results" / "iql_training" / "model_real_world.pt"
    logging.basicConfig(level=logging.INFO)
    evaluate_iql(
        checkpoint_path=checkpoint_path.resolve(),
        config_overwrite=evaluation_config(),
        series_name="iql_real_world_14day",
        run_name="model_real_world",
    )


if __name__ == "__main__":
    main()
