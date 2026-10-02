"""Near-zero heat production must remain unavailable through evaluation reporting."""

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.evaluation import (
    EpisodeEvaluator as HeatingNetworksEvaluator,
)
from eta_factory_thermal_system_operation.eta_hnht_only.hnht_utils.evaluation import (
    INVALID_METRIC_VALUES,
    EpisodeEvaluator,
)
from eta_factory_thermal_system_operation.utils.evaluation_utils import metrics
from eta_factory_thermal_system_operation.utils.evaluation_utils.results import (
    EpisodeResult,
    EvaluationResult,
    aggregate_metrics,
    flatten_metrics,
)


@pytest.mark.parametrize("energy", [-1.0, 0.0, 1e-47, 1e-6, float("nan"), float("inf")])
def test_cost_ratio_without_measurable_production_is_unavailable(energy: float) -> None:
    assert math.isnan(metrics.costs_of_thermal_energy(0.01, energy))


def test_cost_ratio_threshold_is_configurable_and_preserves_negative_costs() -> None:
    assert math.isnan(metrics.costs_of_thermal_energy(1, 0.1, min_thermal_energy_kwh=0.1))
    assert metrics.costs_of_thermal_energy(-1, 0.2, min_thermal_energy_kwh=0.1) == -5
    assert metrics.costs_of_thermal_energy(2, 20) == 0.1


@pytest.mark.parametrize("threshold", [-1.0, float("nan"), float("inf")])
def test_invalid_production_threshold_is_rejected(threshold: float) -> None:
    with pytest.raises(ValueError, match="finite and nonnegative"):
        metrics.costs_of_thermal_energy(1, 1, min_thermal_energy_kwh=threshold)


@pytest.mark.parametrize("energy", [0.0, 1e-47, metrics.MIN_THERMAL_ENERGY_KWH, 0.2])
def test_cost_and_emission_ratios_use_the_same_unrounded_threshold(energy: float) -> None:
    data = pd.DataFrame(
        {
            "HNHT_CHP1System_WMZ32x_sensorState_fHeatFlowRate": [energy, energy],
            "HNHT_CHP2System_WMZ32x_sensorState_fHeatFlowRate": [0.0, 0.0],
            "HNHT_CondensingBoilerSystem_WMZ331_sensorState_fHeatFlowRate": [0.0, 0.0],
            "HNHT_CentralMachineHeatingSystem_WMZ300_sensorState_fHeatFlowRate": [1.0, 1.0],
            "HNHT_StaticHeatingSystem_WMZ350_sensorState_fHeatFlowRate": [0.0, 0.0],
            "HNHT_HNLT_HeatExchanger1System_WMZ215_sensorState_fHeatFlowRate": [0.0, 0.0],
            "hnht_electricity_consumption": [1.0, 1.0],
            "hnht_gas_consumption": [0.0, 0.0],
            "electricity_CO2_intensity_gCO2_per_kWh": [400.0, 400.0],
            "gas_CO2_intensity_gCO2_per_kWh": [200.0, 200.0],
        }
    )
    evaluator = EpisodeEvaluator(None, data, 1800, 3600)
    thermal = evaluator._calculate_thermal_energy_totals(0.5, total_costs=0.01)
    emissions = evaluator._calculate_emission_metrics(thermal, 0.5)
    assert thermal["energy_thermal_produced"] == energy
    assert thermal["energy_thermal_consumed"] == 1
    if energy <= metrics.MIN_THERMAL_ENERGY_KWH:
        assert math.isnan(thermal["costs_of_thermal_energy"])
        assert math.isnan(emissions["CO2_of_thermal_energy"])
    else:
        assert thermal["costs_of_thermal_energy"] == pytest.approx(0.05)
        assert emissions["CO2_of_thermal_energy"] == pytest.approx(2)


def test_null_metrics_round_trip_and_keep_exclusion_counts(tmp_path: Path) -> None:
    name = "costs/costs_of_thermal_energy"
    episodes = [
        EpisodeResult(i, 1, {}, {"costs": {"costs_of_thermal_energy": {"value": value, "unit": "Euro/kWh"}}})
        for i, value in enumerate([float("nan"), None, float("inf"), -1.0, 0.2])
    ]
    summary = aggregate_metrics(episodes, {})
    assert summary[name].mean == pytest.approx(-0.4)
    assert summary[name].count == 2
    assert summary[name].excluded == 3
    assert flatten_metrics(episodes[0].metrics) == {}
    episode_path = tmp_path / "episode.json"
    episodes[0].save(episode_path)
    assert json.loads(episode_path.read_text())["metrics"]["costs"]["costs_of_thermal_energy"]["value"] is None
    assert math.isnan(episodes[0].metrics["costs"]["costs_of_thermal_energy"]["value"])
    report = EvaluationResult(None, 123, 5, {}, episodes, summary, tmp_path / "report.json")
    report.save()
    loaded = EvaluationResult.load(report.report_path)
    assert aggregate_metrics(loaded.episodes, {}) == summary


def test_all_unavailable_values_keep_the_metric_and_have_no_mean() -> None:
    summary = aggregate_metrics([EpisodeResult(1, 1, {}, {"costs": {"value": float("nan")}})], {})
    assert summary["costs"].mean is None
    assert summary["costs"].std is None
    assert summary["costs"].count == 0
    assert summary["costs"].excluded == 1


def test_legacy_evaluator_json_also_serializes_unavailable_values_as_null(tmp_path: Path) -> None:
    evaluator = EpisodeEvaluator(tmp_path, pd.DataFrame(), 180, 1800)
    evaluator._save_dict_if_requested({"costs": {"value": float("nan"), "unit": "Euro/kWh"}}, Path("metric.json"))
    assert json.loads((tmp_path / "metric.json").read_text())["costs"]["value"] is None


@pytest.mark.parametrize("status", [[], [0, 0, 0], [1, 1, 1], [1, 1, 0], [0, 1, 1]])
def test_runtime_without_a_complete_on_period_is_unavailable(status: list[int]) -> None:
    assert math.isnan(metrics.mean_runtime(status, 1800))


@pytest.mark.parametrize("evaluator_type", [EpisodeEvaluator, HeatingNetworksEvaluator])
@pytest.mark.parametrize("has_complete_runtime", [False, True])
def test_runtime_average_uses_only_complete_observations(evaluator_type, has_complete_runtime: bool) -> None:
    data = pd.DataFrame(
        {
            "HNHT_CHP1System_CHP_bStatusOn": [0, 1, 1, 0] if has_complete_runtime else [0, 0, 0, 0],
            "HNHT_CHP2System_CHP_bStatusOn": [0, 0, 0, 0],
        }
    )
    evaluator = evaluator_type(None, data, 1800, 7200)
    system = {name: {"min_runtime": {"value": 3}} for name in ("chp1", "chp2")}
    result = evaluator._calculate_runtime_metrics(system)
    assert math.isnan(result["chp2_mean_runtime"])
    if has_complete_runtime:
        assert result["chp1_mean_runtime"] == 1
        assert result["chp_mean_runtime"] == 1
    else:
        assert math.isnan(result["chp1_mean_runtime"])
        assert math.isnan(result["chp_mean_runtime"])


@pytest.mark.parametrize("evaluator_type", [EpisodeEvaluator, HeatingNetworksEvaluator])
@pytest.mark.parametrize(
    ("gas", "electricity"),
    [
        (0.0, 0.0),
        (1e-47, 0.0),
        (0.0, 1e-47),
        (metrics.MIN_THERMAL_ENERGY_KWH / 2, metrics.MIN_THERMAL_ENERGY_KWH / 2),
        (metrics.MIN_THERMAL_ENERGY_KWH, metrics.MIN_THERMAL_ENERGY_KWH),
        (10.0, 0.0),
        (0.0, 10.0),
        (float("nan"), 0.0),
        (float("inf"), 0.0),
        (-1.0, 0.0),
    ],
)
def test_efficiency_without_measurable_energy_input_is_unavailable(
    evaluator_type, gas: float, electricity: float
) -> None:
    evaluator = evaluator_type(None, pd.DataFrame(), 180, 1800)
    result = evaluator._calculate_efficiency(
        {
            "energy_electrical_consumption": electricity,
            "energy_electrical_production": 2,
            "energy_gas_consumption": gas,
        },
        {"energy_thermal_consumed": 5, "energy_thermal_stored": 1},
    )
    energy_input = gas + electricity
    if not math.isfinite(energy_input) or energy_input <= metrics.MIN_THERMAL_ENERGY_KWH:
        assert all(math.isnan(value) for value in result.values())
    else:
        assert result["thermal_energy_efficiency"] == pytest.approx(6 / energy_input * 100)
        assert result["overall_energy_efficiency"] == pytest.approx(8 / energy_input * 100)


@pytest.mark.parametrize("evaluator_type", [EpisodeEvaluator, HeatingNetworksEvaluator])
@pytest.mark.parametrize("energy", [0.0, 1e-47, metrics.MIN_THERMAL_ENERGY_KWH, 0.2, float("nan"), float("inf")])
def test_both_evaluators_guard_specific_emissions_with_the_shared_threshold(evaluator_type, energy: float) -> None:
    data = pd.DataFrame(
        {
            "hnht_electricity_consumption": [1.0],
            "hnht_gas_consumption": [0.0],
            "electricity_consumption": [1.0],
            "gas_consumption": [0.0],
            "electricity_CO2_intensity_gCO2_per_kWh": [400.0],
            "gas_CO2_intensity_gCO2_per_kWh": [200.0],
        }
    )
    evaluator = evaluator_type(None, data, 3600, 3600)
    result = evaluator._calculate_emission_metrics({"energy_thermal_produced": energy}, 1.0)
    if not math.isfinite(energy) or energy <= metrics.MIN_THERMAL_ENERGY_KWH:
        assert math.isnan(result["CO2_of_thermal_energy"])
    else:
        assert result["CO2_of_thermal_energy"] == pytest.approx(2.0)


@pytest.mark.parametrize("metric", list(INVALID_METRIC_VALUES))
def test_historical_and_new_unavailable_values_can_be_aggregated_together(metric: str) -> None:
    episodes = [EpisodeResult(i, 1, {}, {metric: value}) for i, value in enumerate([-1, float("nan"), None, 2])]
    summary = aggregate_metrics(episodes, INVALID_METRIC_VALUES)[metric]
    assert summary.mean == 2
    assert summary.count == 1
    assert summary.excluded == 3
