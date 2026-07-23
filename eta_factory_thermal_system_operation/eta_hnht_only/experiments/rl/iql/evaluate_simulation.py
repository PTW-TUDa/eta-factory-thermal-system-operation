from __future__ import annotations

import json
import logging
import numbers
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from eta_ctrl.core import EtaCtrl

from eta_factory_thermal_system_operation.drl_utils.iql.callbacks import IQLTrainingCallback
from eta_factory_thermal_system_operation.drl_utils.iql.policy import IQLPolicy
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT

SECONDS_PER_DAY = 24 * 60 * 60


class IQLEtaCtrl(EtaCtrl):
    """Load an IQL checkpoint through ETA Ctrl's model hook."""

    def __init__(self, *args: Any, checkpoint_path: Path, device: str = "auto", **kwargs: Any) -> None:
        """Store the checkpoint options and initialize ETA Ctrl."""

        self.checkpoint_path = Path(checkpoint_path)
        self.iql_device = device
        super().__init__(*args, **kwargs)

    def _prepare_model(self, *, reset: bool = False) -> None:
        """Load the IQL policy instead of constructing an SB3 model."""

        del reset
        self.model = IQLPolicy(self.checkpoint_path, device=self.iql_device)


def evaluation_config() -> dict[str, Any]:
    """Return the deterministic 14-day simulation scenario used for IQL evaluation.

    The scenario begins on 26 September 2025, uses the experiment's three-minute
    sampling interval, and fixes the initial storage temperatures so different
    policies and sweep trials start from the same thermal state.
    """

    return {
        "settings": {
            "scenario_time_begin": "2025-09-26 00:00",
            "scenario_time_end": "2025-12-01 00:00",
            "n_environments": 1,
            "n_episodes_play": 1,
            "episode_duration": SECONDS_PER_DAY * 14,
            "sampling_time": 180,
            "plot_interval": 1,
            "use_random_time_slice": False,
        },
        "environment_specific": {
            "save_wandb_summary_on_render": True,
            "consider_algorithm_permission": False,
            "buffer_storage_upper_init_range": [60, 60],
            "buffer_storage_mid_init_range": [50, 50],
            "buffer_storage_lower_init_range": [45, 45],
            "vsi_storage_upper_init_range": [65, 65],
            "vsi_storage_mid_init_range": [55, 55],
            "vsi_storage_lower_init_range": [53.5, 53.5],
        },
    }


def flatten_metrics(data: Mapping[str, Any], prefix: str = "") -> dict[str, float]:
    """Flatten numeric environment metrics for W&B."""

    flattened: dict[str, float] = {}
    for key, value in data.items():
        name = f"{prefix}/{key}" if prefix else key
        if isinstance(value, Mapping) and isinstance(value.get("value"), numbers.Number):
            flattened[name] = float(value["value"])
        elif isinstance(value, Mapping):
            flattened.update(flatten_metrics(value, name))
        elif isinstance(value, numbers.Number):
            flattened[name] = float(value)
    return flattened


def evaluate_iql(
    *,
    checkpoint_path: Path,
    config_overwrite: Mapping[str, Any],
    series_name: str,
    run_name: str,
    device: str = "auto",
    callback: IQLTrainingCallback | None = None,
) -> dict[str, float]:
    """Run the simulation and forward its generated summary metrics."""

    experiment = IQLEtaCtrl(
        root_path=HNHT_ROOT,
        config_name="config",
        config_overwrite=dict(config_overwrite),
        config_relpath="experiments/rl/iql",
        checkpoint_path=checkpoint_path,
        device=device,
    )
    experiment.play(series_name=series_name, run_name=run_name)
    if experiment.config_run is None:
        raise RuntimeError("ETA Ctrl did not create an evaluation result configuration.")
    summary_path = experiment.config_run.series_results_path / f"{run_name}_wandb_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    metrics = {f"eval/{name}": value for name, value in flatten_metrics(summary).items()}
    if callback is not None:
        callback.on_evaluation_end(metrics)
    return metrics


def main() -> None:
    """Evaluate the selected checkpoint on the 14-day simulation scenario."""

    checkpoint_path = HNHT_ROOT / "results" / "iql_training" / "model.pt"
    logging.basicConfig(level=logging.INFO)
    evaluate_iql(
        checkpoint_path=checkpoint_path.resolve(),
        config_overwrite=evaluation_config(),
        series_name="iql_experiment",
        run_name="experiment_1",
    )


if __name__ == "__main__":
    main()
