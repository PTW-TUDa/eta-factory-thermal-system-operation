import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.envs import StateConfig

from eta_factory_thermal_system_operation.eta_heating_networks.controller.mbc_controller import MBCController
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import evaluate
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.boiler_comparison import (
    boiler_trace,
    comparison_trace,
    controller_observed_interval_energy,
    diagnostic_gate,
    differing_forecast_periods,
    resume_manifest,
    run_or_reuse,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.evaluate import forecast_environment
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.action_maps import (
    BASELINE_MBC_ACTIONS,
    MBCComponentActionAdapter,
)
from eta_factory_thermal_system_operation.eta_heating_networks.heating_network_utils.boiler_dispatch import (
    BOILER_OBSERVATIONS,
    BOILER_RETURN_K,
    BOILER_VOLUME_FLOW_M3_S,
    boiler_temperature,
)
from eta_factory_thermal_system_operation.eta_heating_networks.paths import (
    HEATING_NETWORKS_ROOT,
    MBC_AGENTS_CONFIG_PATH,
)

PREFIX = "HNHT_CondensingBoilerSystem"
ON = f"{PREFIX}_control_bSetStatusOnAlgorithm"
SETPOINT = f"{PREFIX}_setSetPoint_fSetPointAlgorithm"


def observations():
    return {BOILER_RETURN_K: 323.15, BOILER_VOLUME_FLOW_M3_S: 1 / 3600}


def adapt(mode="quantity_temperature", power=20, observation=None, on=1):
    adapter = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS, boiler_dispatch_mode=mode)
    raw = dict.fromkeys(BASELINE_MBC_ACTIONS, 1.0)
    raw.update({ON: on, SETPOINT: power})
    values = adapter.adapt(raw, observations() if observation is None else observation)
    return dict(zip(BASELINE_MBC_ACTIONS, values, strict=True)), adapter.boiler_diagnostic


@pytest.mark.parametrize("production", [0, 1])
def test_default_and_explicit_fixed_are_identical(production):
    raw = {ON: 1, SETPOINT: 20}
    obs = observations() | {"bProductionModeActivated": production}
    default = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS).adapt(raw, obs)
    fixed = MBCComponentActionAdapter(BASELINE_MBC_ACTIONS, boiler_dispatch_mode="fixed_temperature").adapt(raw, obs)
    np.testing.assert_array_equal(default, fixed)
    assert default[BASELINE_MBC_ACTIONS.index(SETPOINT)] == (74 if production else 59)


def test_non_clipped_inverse_and_explicit_si_conversions():
    result, diagnostic = adapt()
    assert diagnostic["return_temperature_c"] == pytest.approx(50)
    assert diagnostic["volume_flow_m3_h"] == pytest.approx(1)
    assert result[SETPOINT] == pytest.approx(50 + 3600 * 20 / 4180)
    assert diagnostic["status"] == "normal"
    higher, _ = adapt(power=25)
    assert higher[SETPOINT] > result[SETPOINT]
    assert 59 < result[SETPOINT] < higher[SETPOINT] < 82


@pytest.mark.parametrize(("production", "expected"), [(0, 59), (1, 74)])
def test_lower_clipping(production, expected):
    mapped, diagnostic = adapt(power=1, observation=observations() | {"bProductionModeActivated": production})
    assert mapped[SETPOINT] == expected
    assert diagnostic["status"] == "lower_bound_clipped"


def test_upper_clipping():
    mapped, diagnostic = adapt(power=100)
    assert mapped[SETPOINT] == 82
    assert diagnostic["status"] == "upper_bound_clipped"


@pytest.mark.parametrize("flow", [None, 0, -1, 0.001 / 3600, np.nan, np.inf, "invalid"])
def test_invalid_flow_falls_back_without_epsilon(flow):
    obs = observations()
    if flow is None:
        obs.pop(BOILER_VOLUME_FLOW_M3_S)
    else:
        obs[BOILER_VOLUME_FLOW_M3_S] = flow
    mapped, diagnostic = adapt(observation=obs)
    assert mapped[SETPOINT] == 59
    assert diagnostic["status"] == "fallback"
    assert diagnostic["reason"]


@pytest.mark.parametrize("temperature", [None, np.nan, np.inf, 10, 400, "invalid"])
def test_invalid_temperature_falls_back(temperature):
    obs = observations() | {"bProductionModeActivated": 1}
    if temperature is None:
        obs.pop(BOILER_RETURN_K)
    else:
        obs[BOILER_RETURN_K] = temperature
    mapped, diagnostic = adapt(observation=obs)
    assert mapped[SETPOINT] == 74
    assert diagnostic["status"] == "fallback"


@pytest.mark.parametrize("power", [None, -1, np.nan, np.inf, "invalid", 1e308])
def test_invalid_power_falls_back(power):
    assert boiler_temperature(power, 59, observations())["status"] == "fallback"


def test_zero_power_lower_clip_does_not_change_activation():
    mapped, _ = adapt(power=0, on=1)
    assert mapped[ON] == 1
    assert mapped[SETPOINT] == 59
    off, diagnostic = adapt(on=0)
    assert off[ON] == off[SETPOINT] == 0
    assert diagnostic["status"] == "off"


def test_only_boiler_temperature_changes():
    fixed, _ = adapt(mode="fixed_temperature")
    quantity, _ = adapt()
    assert fixed[SETPOINT] != quantity[SETPOINT]
    for name in BASELINE_MBC_ACTIONS:
        if name != SETPOINT:
            assert fixed[name] == quantity[name]


def test_invalid_mode_and_non_simulation_environment_rejected():
    with pytest.raises(ValueError, match="boiler_dispatch_mode"):
        MBCComponentActionAdapter(BASELINE_MBC_ACTIONS, boiler_dispatch_mode="invalid")
    with pytest.raises(ValueError, match="simulation"):
        MBCController(env=SimpleNamespace(envs=[object()]), boiler_dispatch_mode="quantity_temperature")


def test_optional_state_extension_preserves_canonical_contract_and_fmu_units(tmp_path, monkeypatch):
    canonical = HEATING_NETWORKS_ROOT / "experiments/mbc/state_variables.csv"
    before = canonical.read_bytes()
    local_canonical = tmp_path / "experiments/mbc/state_variables.csv"
    local_canonical.parent.mkdir(parents=True)
    local_canonical.write_bytes(before)
    monkeypatch.setattr(evaluate, "HEATING_NETWORKS_ROOT", tmp_path)
    agents = json.loads(MBC_AGENTS_CONFIG_PATH.read_text())
    with forecast_environment(agents, "current", tmp_path / "bid.csv", boiler_diagnostics=True) as path:
        assert path is not None
        assert path.is_relative_to(tmp_path)
        states = pd.read_csv(path, sep=";", dtype=str, keep_default_na=False)
        original = pd.read_csv(canonical, sep=";", dtype=str, keep_default_na=False)
        pd.testing.assert_frame_equal(states.iloc[: len(original)], original)
        config = StateConfig.from_file(Path(path.parent), path.name)
        assert set(config.actions) == set(BASELINE_MBC_ACTIONS)
        assert BOILER_RETURN_K in config.observations
        assert BOILER_VOLUME_FLOW_M3_S in config.observations
        for name in BOILER_OBSERVATIONS:
            assert name not in config.ext_inputs
            assert name in config.ext_outputs
    assert canonical.read_bytes() == before
    with ZipFile(HEATING_NETWORKS_ROOT / "environment/eta_heating_networks.fmu") as archive:
        root = ET.fromstring(archive.read("modelDescription.xml"))
    variables = {v.get("name"): v for v in root.find("ModelVariables")}
    for name in BOILER_OBSERVATIONS.values():
        assert name in variables
    assert variables[BOILER_OBSERVATIONS[BOILER_RETURN_K]][0].get("unit") == "K"
    assert variables[BOILER_OBSERVATIONS[BOILER_VOLUME_FLOW_M3_S]][0].get("unit") == "m3/s"


def test_diagnostic_gate_never_ignores_original_values_or_unexpected_columns(tmp_path):
    left, right = tmp_path / "left", tmp_path / "right"
    for directory in (left, right):
        directory.mkdir()
        pd.DataFrame({"allocation": [2.0]}).to_csv(directory / "baseline_bidding_log.csv", index=False)
        (directory / "baseline_000-01_episode_evaluation.json").write_text('{"value": 1}')
    frame = pd.DataFrame({"action": [0.0, 1.0]})
    frame.to_csv(left / "baseline_000-01_episode.csv", sep=";", index=False)
    extended = frame.assign(**dict.fromkeys(BOILER_OBSERVATIONS, 0.0))
    path = right / "baseline_000-01_episode.csv"
    extended.to_csv(path, sep=";", index=False)
    assert diagnostic_gate(left, right)["passed"]
    extended.action = [0.0, 2.0]
    extended.to_csv(path, sep=";", index=False)
    with pytest.raises(RuntimeError, match="gate failed"):
        diagnostic_gate(left, right)
    extended.assign(unexpected=0).to_csv(path, sep=";", index=False)
    with pytest.raises(RuntimeError, match="unexpected columns"):
        diagnostic_gate(left, right)


def test_comparison_distinguishes_clipping_from_physical_insensitivity():
    frame = pd.DataFrame(
        {
            "time_s": [0, 180],
            "period": [0, 0],
            "allocated_sell_kwh": [2.0, 2.0],
            "requested_power_kw": [8.0, 8.0],
            "written_setpoint_c": [59.0, 59.0],
            "selected_setpoint_c": [59.0, 59.0],
            "physical_heat_kw": [5.0, 5.0],
            "status": ["lower_bound_clipped", "lower_bound_clipped"],
            "return_temperature_c": [50.0, 50.0],
            "volume_flow_m3_h": [1.0, 1.0],
            "written_on": [1, 1],
        }
    )
    other = frame.assign(allocated_sell_kwh=3.0, requested_power_kw=12.0)
    trace, counts = comparison_trace(frame, other)
    assert trace.same_action_lower_bound_clipped.all()
    assert not trace.chain.any()
    assert counts["period_counts_any_step"]["different_allocation"] == 1
    assert counts["step_counts"]["different_written_setpoint"] == 0


def test_forecast_exposure_uses_forward_delivery_not_issue():
    frame = pd.DataFrame(
        {
            "market_id": ["HNHT"],
            "time": [0],
            "product_type": [3600],
            "lead_time": [3600],
            "record_type": ["clearing"],
            "forecast_point_kw_StaticHeatingSystem": [-1.0],
            "forecast_point_kw_UnderfloorHeatingSystem": [np.nan],
            "forecast_point_kw_InnerCapillaryTubeMatsSystem": [np.nan],
        }
    )
    other = frame.assign(forecast_point_kw_StaticHeatingSystem=-2.0)
    result = differing_forecast_periods(frame, other)
    assert {period for period, changed in result.items() if changed} == {4, 5, 6, 7}
    with pytest.raises(RuntimeError, match="identities"):
        differing_forecast_periods(frame, other.assign(time=900))


def test_controller_integration_preserves_float32_observations_and_terminal_precision():
    power = np.full(480, 13.123456789)
    result = controller_observed_interval_energy(power)
    assert result[0] == pytest.approx(float(np.float32(power[0])) * 0.25, abs=1e-15)
    assert result[-1] == pytest.approx((4 * float(np.float32(power[0])) + power[-1]) * 0.05, abs=1e-15)
    assert result[0] != power[0] * 0.25
    with pytest.raises(ValueError, match="480"):
        controller_observed_interval_energy(power[:-1])


def test_boiler_trace_preserves_serialized_float32_action_readbacks(tmp_path):
    setpoint = float(np.float32(62.304412841796875))
    episode = pd.DataFrame(
        {
            SETPOINT: [setpoint] * 481,
            ON: 1,
            "diagnostic_CB_selected_setpoint_C": setpoint,
            "diagnostic_CB_nested_selected_setpoint_C": setpoint,
            "diagnostic_CB_selected_on": 1,
            "diagnostic_CB_physical_on": 1,
            f"{PREFIX}_WMZ331_sensorState_fHeatFlowRate": 10,
            f"{PREFIX}_P_gas": 11,
        }
    )
    episode.to_csv(tmp_path / "baseline_000-01_episode.csv", sep=";", decimal=",", index=False)
    dispatch = pd.DataFrame(
        {
            "time_s": np.arange(480) * 180,
            "allocated_sell_kwh": 2.5,
            "allocated_buy_kwh": 0,
            "requested_power_kw": 10,
            "mapped_temperature_c": setpoint,
            "status": "normal",
        }
    )
    dispatch.to_csv(tmp_path / "baseline_boiler_dispatch.csv", index=False)
    pd.DataFrame(
        {
            "market_id": ["HNHT"] * 96,
            "settlement_start_s": np.arange(96) * 900,
            "settled_real_energy_pos_CondensingBoilerSystem": 2.5,
            "settled_real_energy_neg_CondensingBoilerSystem": 0,
        }
    ).to_csv(tmp_path / "baseline_bidding_log.csv", index=False)
    trace, _, metrics = boiler_trace(tmp_path)
    assert trace.written_setpoint_c.eq(setpoint).all()
    assert metrics["maximum_controller_integration_vs_settlement_kwh"] == 0


def test_resume_keeps_completed_simulation_artifacts_and_rejects_changed_command(tmp_path):
    directory = tmp_path / "per_run/test"
    directory.mkdir(parents=True)
    (directory / "command.json").write_text(json.dumps({"command": ["test"]}))
    (directory / "baseline_000-01_episode_evaluation.json").write_text("{}")
    (directory / "baseline_bidding_log.csv").write_text("time\n0\n")
    episode = directory / "baseline_000-01_episode.csv"
    pd.DataFrame({"terminate_step": [0] * 481}).to_csv(episode, sep=";", index=False)
    before = episode.read_bytes()
    assert run_or_reuse(tmp_path, ["test"], "test", resume=True) == directory
    assert episode.read_bytes() == before
    with pytest.raises(RuntimeError, match="command differs"):
        run_or_reuse(tmp_path, ["different"], "test", resume=True)
    (directory / "command.json").write_text(json.dumps({"command": ["test", "--boiler-diagnostics"]}))
    with pytest.raises(RuntimeError, match="incomplete"):
        run_or_reuse(tmp_path, ["test", "--boiler-diagnostics"], "test", resume=True)


def test_analysis_resume_preserves_original_simulation_provenance():
    original = {
        "status": "preregistered",
        "commands": {"run": ["sim"]},
        "reference_hashes": {"ref": "old"},
        "source_hashes": {"controller": "same", "analysis": "original-analysis"},
    }
    current = deepcopy(original)
    current["source_hashes"]["analysis"] = "new-analysis"
    result, runtime = resume_manifest(original, current, "analysis")
    assert result["source_hashes"]["analysis"] == "original-analysis"
    assert result["analysis_revisions"][0]["analysis_sha256"] == "new-analysis"
    assert runtime == {"controller": "same"}


@pytest.mark.parametrize("changed", ["controller", "commands", "reference_hashes", "complete"])
def test_analysis_resume_rejects_runtime_or_reference_changes(changed):
    original = {
        "status": "preregistered",
        "commands": {"run": ["sim"]},
        "reference_hashes": {"ref": "old"},
        "source_hashes": {"controller": "same", "analysis": "old"},
    }
    current = deepcopy(original)
    if changed == "controller":
        current["source_hashes"]["controller"] = "different"
    elif changed == "complete":
        original["status"] = "complete"
    else:
        current[changed] = {}
    with pytest.raises(RuntimeError):
        resume_manifest(original, current, "analysis")
    assert "analysis_revisions" not in original
