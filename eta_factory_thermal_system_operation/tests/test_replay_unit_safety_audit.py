"""Offline evidence tests and deliberately unresolved physical unit-contract assertions."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.core import EtaCtrl
from eta_ctrl.envs import StateConfig, StateVar
from eta_ctrl.envs.sim_env import SimEnv
from eta_ctrl.simulators import FMUSimulator
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import (
    replay_safety_analysis as safety,
    replay_unit_safety_audit as audit,
    replay_unit_trace as units,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_data import load_replay_dataset
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_analysis import (
    DEFAULT_RUN,
    load_week,
)


@pytest.fixture(autouse=True)
def no_physical_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("This investigation must not instantiate/step a native FMU, execute a controller or train")

    for cls, methods in (
        (FMUSimulator, ("__init__", "step")),
        (FMU2Slave, ("__init__", "doStep", "instantiate")),
        (SimEnv, ("_init_simulator", "step", "simulate")),
        (EtaCtrl, ("play", "prepare_model", "_prepare_environments")),
    ):
        for method in methods:
            monkeypatch.setattr(cls, method, forbidden)


@pytest.fixture(scope="module")
def evidence():
    if not DEFAULT_RUN.exists():
        pytest.skip("Existing ignored physical evidence required; never create a replacement run")
    run = load_week(DEFAULT_RUN)
    dataset = load_replay_dataset("S1", "ORIGINAL")
    trace, metadata = units.input_trace(run, dataset)
    return SimpleNamespace(run=run, dataset=dataset, trace=trace, metadata=metadata)


def test_source_replay_ordinary_and_recorder_values_match(evidence):
    table = evidence.trace
    assert len(table) == 24
    for column in ("replay_value", "manager_value", "state_value", "offline_setReal_value"):
        np.testing.assert_allclose(table[column], table.source_value, atol=1e-10, rtol=0)
    assert table.source_unit_contract.eq("kW").all()
    assert table.source_sign.eq("signed injection").all()
    assert table.fmi_unit.isna().all()
    assert table.internal_unit.eq("W").all()
    assert table.fmi_causality.eq("input").all()


def test_first_ictm_and_ufh_numeric_interface_values_are_not_scaled(evidence):
    table = evidence.trace.loc[evidence.trace["sample"].eq("first") & evidence.trace.context.eq("replay")]
    values = table.set_index("agent").offline_setReal_value
    assert values.InnerCapillaryTubeMatsSystem == pytest.approx(-39.00372314453125)
    assert values.UnderfloorHeatingSystem == pytest.approx(-5.470227241516113)


def test_implicit_defaults_and_ineffective_scenario_scaling_are_exposed(evidence):
    cases = audit.scaling_cases(evidence.dataset)
    np.testing.assert_allclose(cases.offline_FMI_number, cases.source_kw, rtol=0, atol=1e-12)
    assert cases.loc[cases["case"].eq("external_mult_1000_copy"), "state_value"].iloc[0] == pytest.approx(
        -5470.227241516113
    )
    assert cases.loc[cases["case"].eq("scenario_mult_1000_copy"), "state_value"].iloc[0] == pytest.approx(
        -5.470227241516113
    )
    full = StateConfig.from_file(units.ROOT, "experiments/mbc/state_variables.csv")
    assert full.vars["fHeatFlowRate_UnderfloorHeating"].ext_scale_mult == 1
    assert full.vars["fHeatFlowRate_UnderfloorHeating"].scenario_scale_mult == 1


@pytest.mark.parametrize(("source", "target"), [(None, "W"), ("kW", None), ("unknown", "W")])
def test_missing_or_unknown_unit_metadata_fails_closed(source, target):
    with pytest.raises(ValueError, match="Unknown/missing"):
        units.required_multiplier(source, target)


@pytest.mark.parametrize("factor", [1, 1_000_000])
def test_unit_detector_rejects_missing_and_double_conversion(factor):
    with pytest.raises(ValueError, match="Unit-contract violation"):
        units.validate_multiplier(factor, units.required_multiplier("kW", "W"))
    units.validate_multiplier(1000, units.required_multiplier("kW", "W"))


def test_unknown_fmi_mapping_is_rejected_before_native_execution():
    manager = SimpleNamespace(get_scenario_state_var=lambda **kwargs: np.array([-5.0]))
    var = StateVar(name="test", is_ext_input=True, ext_id="missing", from_scenario=True, scenario_id="raw")
    with pytest.raises(ValueError, match="Unknown FMI"):
        units.capture_inputs(manager, [var], {})


def test_fmpy_ctypes_recorder_has_no_unit_transformation():
    recorder = units.RecordingFMI()
    recorder.setReal([620756996], [-5.470227241516113])
    assert recorder.captured == {620756996: -5.470227241516113}


def test_authorization_events_are_sample_windows_not_supply_failures(evidence):
    summary, tables = safety.authorization_review(evidence.run, evidence.dataset)
    events = tables["authorization_episodes"]
    assert summary["events"] == 24
    assert summary["samples"] == 348
    assert summary["sample_hours"] == pytest.approx(17.4)
    assert summary["longest_sample_hours"] == pytest.approx(1.55)
    assert summary["whole_mas_disabled"] is False
    assert summary["supply_interruption_verified"] is False
    assert summary["market_activity_continues"] is True
    assert summary["true_continuous_duration"] is None
    assert summary["HP_and_network_permission_mismatches"] == 0
    assert (events.sample_window_end_s - events.first_flagged_s).eq(events.samples * 180).all()
    assert events.HNLT_clearing_rows.sum() > 0
    assert events.HNLT_settled_periods.sum() > 0


def test_episode_detector_empty_and_irregular_cases():
    assert safety.sampled_episodes(pd.Series(False, index=[0, 180, 360])).empty
    with pytest.raises(ValueError, match="regular"):
        safety.sampled_episodes(pd.Series([True, False], index=[0, 190]))


def test_power_integral_is_kw_times_seconds_over_3600():
    assert safety.end_sample_energy_kwh([12] * 5) == 3
    with pytest.raises(ValueError, match="Nonfinite"):
        safety.end_sample_energy_kwh([np.nan])


def test_hp_book_identity_is_not_fabricated_independent_energy_balance(evidence):
    result, table, periods = safety.hp_energy_review(evidence.run)
    assert result["classification"] == "NOT VERIFIABLE"
    assert result["book_source_kwh"] == pytest.approx(117.394963808, abs=1e-6)
    assert periods.independent_physical_residual_kwh.isna().all()
    assert table.independent_source_kwh.isna().all()
    assert table.loc[table["filter"].eq("electric_OFF_or_tiny"), "apparent_heating_energy_ratio"].isna().all()


def test_next_scenario_profile_and_applied_physical_interval_are_not_conflated(evidence):
    table = safety.timing_review(evidence.run).set_index("agent")
    assert table.loc["UnderfloorHeatingSystem", "difference_kwh"] == pytest.approx(5.470227241516113 * 0.05)
    assert table.loc["InnerCapillaryTubeMatsSystem", "difference_kwh"] == pytest.approx(39.00372314453125 * 0.05)


def test_hnlt_peak_preserves_both_original_clocks(evidence):
    summary, _ = safety.hnlt_peak_review(evidence.run, evidence.dataset)
    assert summary["time_s"] == 528660
    assert summary["observation_context"]["source_utc"] == "2025-05-06T02:51:00+00:00"
    assert summary["preceding_physical_input"]["source_utc"] == "2025-05-06T02:48:00+00:00"
    assert summary["raw_state"]["Strategy_localState_bAlgorithmPermission_HNLT"] == 1
    assert summary["hard_safety_compliance"].startswith("NOT ASSESSED")


def test_read_only_analyses_preserve_saved_sources(evidence):
    before = {path.name: units.sha256(path) for path in evidence.run.directory.iterdir() if path.is_file()}
    safety.authorization_review(evidence.run, evidence.dataset)
    safety.hp_energy_review(evidence.run)
    assert {path.name: units.sha256(path) for path in evidence.run.directory.iterdir() if path.is_file()} == before


@pytest.mark.parametrize("agent", list(units.INTERNAL_LOADS))
def test_visible_physical_unit_contract(evidence, agent):
    """Do not xfail or weaken: the unresolved UFH/ICTM source contracts must remain red."""
    row = evidence.trace.loc[evidence.trace.agent.eq(agent)].iloc[0]
    units.validate_multiplier(row.visible_internal_gain, row.required_kw_to_internal_multiplier)
