"""HNHT paths and KPI validity rules for the shared evaluation runner."""

from pathlib import Path

from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import INVALID_METRIC_VALUES
from eta_factory_thermal_system_operation.eta_hnht_only.paths import HNHT_ROOT
from eta_factory_thermal_system_operation.utils.evaluation_utils.runner import EvaluationOutput, EvaluationRunner
from eta_factory_thermal_system_operation.utils.evaluation_utils.scenarios import EvaluationScenario

SCENARIO_DIRECTORY = Path(__file__).with_name("scenarios")


def load_evaluation_scenario(name: str) -> EvaluationScenario:
    """Load one named HNHT JSON scenario."""
    return EvaluationScenario.load(name, SCENARIO_DIRECTORY, HNHT_ROOT)


class HNHTEvaluationRunner(EvaluationRunner):
    """Evaluate an HNHT experiment using the common runner and HNHT KPI rules.

    Select a scenario by name, or omit it to retain the experiment's existing
    evaluation settings. The latter supports established sweep configurations.
    Pass ``config_overwrite()`` to EtaCtrl before calling ``evaluate()``.
    """

    def __init__(self, scenario_name: str | None = None, *, output: EvaluationOutput | None = None) -> None:
        super().__init__(
            scenario=load_evaluation_scenario(scenario_name) if scenario_name is not None else None,
            output=output or EvaluationOutput(),
            invalid_metric_values=INVALID_METRIC_VALUES,
        )
