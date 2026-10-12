"""Run an explicit IQL checkpoint on the classic three-day live scenario."""

from __future__ import annotations

from eta_factory_thermal_system_operation.agents.offline_rl.iql.eta_ctrl_adapter import IQLEtaCtrl
from eta_factory_thermal_system_operation.eta_hnht_only.evaluation.scenario_evaluation import load_evaluation_scenario
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.live_utils.live_safety import live_system_confirmation

CHECKPOINT_PATH = HNHT_ROOT / "results/iql_sweeps/iql_sweep_v2/012/training/step_150000.pt"
SERIES_NAME = "iql_classic_3_day_live"
RUN_NAME = "experiment_1"


def main() -> None:
    checkpoint = CHECKPOINT_PATH.resolve(strict=True)
    config_overwrite = load_evaluation_scenario("classic_3_day_live").config_overwrite()
    with live_system_confirmation():
        experiment = IQLEtaCtrl(
            root_path=HNHT_ROOT,
            config_name="config_live",
            config_relpath="experiments/rl/iql",
            checkpoint_path=checkpoint,
            config_overwrite=config_overwrite,
        )
        experiment.play(series_name=SERIES_NAME, run_name=RUN_NAME)


if __name__ == "__main__":
    main()
