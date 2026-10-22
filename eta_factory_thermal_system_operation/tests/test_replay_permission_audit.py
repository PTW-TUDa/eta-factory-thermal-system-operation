"""Saved evidence and isolated controller tests, not physical or thermal validation."""

from __future__ import annotations

from copy import copy

import numpy as np
import pandas as pd
import pytest
from eta_ctrl.envs.sim_env import SimEnv
from eta_ctrl.simulators import FMUSimulator
from fmpy.fmi2 import FMU2Slave

from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc import replay_permission_audit as audit
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_unit_trace import (
    compiled_metadata,
)
from eta_factory_thermal_system_operation.eta_heating_networks.experiments.mbc.replay_week_analysis import (
    DEFAULT_RUN,
    load_week,
    sha256,
)
from eta_factory_thermal_system_operation.tests.test_hnht_hnlt_mbc_logging import (
    _observation,
    controller_factory as existing_controller_factory,
)


@pytest.fixture(autouse=True)
def forbid_native(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Phase 2G must not construct/step a native FMU")

    for cls, methods in (
        (FMUSimulator, ("__init__", "step")),
        (FMU2Slave, ("__init__", "instantiate", "doStep")),
        (SimEnv, ("_init_simulator",)),
    ):
        for name in methods:
            monkeypatch.setattr(cls, name, forbidden)


@pytest.fixture(scope="module")
def saved():
    if not DEFAULT_RUN.exists():
        pytest.skip("Saved ignored S1 evidence required, never recreate a physical run")
    run = load_week(DEFAULT_RUN)
    schedules = audit.allocation_schedule(run)
    raw, reconstructed = audit.reconstruct_actions(run, schedules, historical_hp1=True)
    variables, _ = compiled_metadata()
    components, alignment = audit.component_review(run, raw, variables)
    return run, raw, reconstructed, components, alignment


def test_all_sixteen_actions_reconstruct_from_logged_trades_and_real_adapters(saved):
    run, _, reconstructed, _, _ = saved
    assert reconstructed.shape == (3360, 16)
    np.testing.assert_allclose(reconstructed, run.actions, atol=1e-10, rtol=0)
    np.testing.assert_array_equal(run.episode[run.actions.columns].iloc[1:], run.actions)


def test_current_and_historical_hp1_mappings_remain_distinct_and_auditable(saved):
    run, raw_historical, historical, _, _ = saved
    raw_current, current = audit.reconstruct_actions(run, audit.allocation_schedule(run))
    pd.testing.assert_frame_equal(raw_current, raw_historical)
    assert current.columns.tolist() == run.report["action_names"]
    unchanged = current.columns.drop(audit.HP1_SETPOINT)
    np.testing.assert_array_equal(current[unchanged], historical[unchanged])
    np.testing.assert_allclose(current[unchanged], run.actions[unchanged], atol=1e-10, rtol=0)
    on = run.actions[audit.HP1_ON].eq(1)
    assert on.sum() == 125
    assert current.loc[on, audit.HP1_SETPOINT].eq(65.0).all()
    assert historical.loc[on, audit.HP1_SETPOINT].eq(338.15).all()
    assert current.loc[~on, audit.HP1_SETPOINT].eq(0).all()
    np.testing.assert_array_equal(current.loc[~on], historical.loc[~on])
    assert audit.MBCComponentActionAdapter.HP1_SETPOINT_C == 65.0
    differences = audit.action_differences(run.actions, current)
    assert len(differences) == 125
    assert differences.action_channel.eq(audit.HP1_SETPOINT).all()
    assert differences.recorded_minus_current.eq(273.15).all()
    assert differences.controller_step_zero_based.tolist() == np.flatnonzero(on).tolist()
    assert differences.decision_time_s.tolist() == run.actions.index[on].tolist()


@pytest.mark.parametrize("defect", ["commit", "dirty", "fmu", "data"])
def test_historical_compatibility_rejects_unverified_provenance(saved, defect):
    original, *_ = saved
    changed = copy(original)
    changed.report = dict(original.report)
    changed.report["git"] = dict(original.report["git"])
    if defect in {"commit", "dirty"}:
        changed.report["git"]["commit" if defect == "commit" else "status_porcelain"] = "unverified"
    else:
        changed.report[f"{defect}_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="Unsupported historical HP1 provenance"):
        audit.reconstruct_actions(changed, {}, historical_hp1=True)


def test_historical_compatibility_rejects_changed_action_artifact(saved, tmp_path):
    original, *_ = saved
    changed = copy(original)
    changed.directory = tmp_path
    (tmp_path / "actions.csv").write_bytes((original.directory / "actions.csv").read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Historical HP1 action artifact hash differs"):
        audit.reconstruct_actions(changed, {}, historical_hp1=True)


def test_action_comparison_rejects_channel_order_changes(saved):
    run, _, reconstructed, _, _ = saved
    with pytest.raises(ValueError, match="Action ordering or timestamps differ"):
        audit.action_differences(run.actions, reconstructed.iloc[:, ::-1])


def test_responses_follow_actions_by_exactly_one_step(saved):
    _, _, _, _, alignment = saved
    assert (alignment.response_time_s - alignment.decision_time_s).eq(180).all()
    assert len(alignment) == 8 * 3360


def test_permission_and_status_are_not_conflated_with_selected_command(saved):
    _, _, _, components, _ = saved
    denied = components.loc[~components.response_permission].set_index("agent")
    assert denied.loc["HeatPump1System", "selected_command_mismatches"] == 293
    assert denied.loc["HeatPump1System", "status_on_samples"] == 212
    assert denied.loc["HeatExchanger1System", "command_on_samples"] == 348
    assert denied.loc["HeatExchanger1System", "status_on_samples"] == 0
    assert pd.isna(denied.loc["HeatExchanger1System", "selected_command_mismatches"])
    assert denied.loc["OuterCapillaryTubeMatsSystem", "command_on_samples"] == 348
    assert denied.loc["OuterCapillaryTubeMatsSystem", "status_on_samples"] == 348
    assert pd.isna(denied.loc["OuterCapillaryTubeMatsSystem", "selected_saved_signal"])
    assert denied.loc["HVFAStorageSystem", "command_on_samples"] == 0
    assert denied.loc["HVFAStorageSystem", "status_on_samples"] == 48


def test_compiled_on_selector_wiring_has_no_invented_manual_input(saved):
    _, _, _, components, _ = saved
    columns = [
        "algorithm_to_u1",
        "automatic_to_u3",
        "activation_to_and",
        "permission_to_and",
        "and_to_switch",
        "switch_to_selected",
    ]
    assert components[columns].eq(True).all().all()
    assert audit.selector_wiring({}, "unknown") == dict.fromkeys(columns)


def test_market_and_settlement_continue_during_denied_decisions(saved):
    run, *_ = saved
    table = audit.market_permission_table(run)
    denied = table.loc[table.market.eq("HNLT") & ~table.decision_permission].set_index("agent")
    assert denied.clearing_rows.eq(124).all()
    assert denied.settlement_rows.eq(70).all()
    assert denied.loc["OuterCapillaryTubeMatsSystem", "cleared_buy_kwh"] > 0


def test_saved_hp_setpoint_feedback_discrepancy_is_characterized_not_corrected(saved):
    run, *_ = saved
    response = run.episode.iloc[1:]
    on = response.HNHT_HNLT_HeatPump1System_control_bSetStatusOnAlgorithm.eq(1)
    selected = response.diagnostic_HP_internal_controlChiller_fSetPoint
    feedback = response.diagnostic_HP_internal_controlChiller_temperature_heatPump
    error = response.diagnostic_HP_internal_controlChiller_heatPump_controlError
    assert on.sum() == 125
    assert selected.loc[on].eq(338.15).all()
    np.testing.assert_allclose(error, selected - feedback, rtol=0, atol=1e-12)
    assert response.loc[on, "diagnostic_HP_internal_controlChiller_heatPump_output"].eq(1).all()


def test_invalid_allocation_is_rejected_without_rewriting_sources(saved):
    original, *_ = saved
    changed = copy(original)
    changed.traces = dict(original.traces)
    changed.traces["market"] = original.traces["market"].copy(deep=True)
    market = changed.traces["market"]
    index = market.index[market.market_id.eq("HNLT") & market.record_type.eq("clearing")][0]
    market.loc[index, "cleared_buy_OuterCapillaryTubeMatsSystem"] = -1
    with pytest.raises(ValueError, match="Invalid saved allocation"):
        audit.allocation_schedule(changed)


def test_existing_controller_keeps_actions_market_and_settlement_when_permission_changes(monkeypatch, tmp_path):
    factory = existing_controller_factory.__wrapped__(monkeypatch, tmp_path)
    enabled_path, denied_path = tmp_path / "enabled.csv", tmp_path / "denied.csv"
    enabled, denied = factory(enabled_path), factory(denied_path)
    try:
        for step in range(10):
            observation = _observation(enabled, step)
            observation.update(dict.fromkeys(audit.PERMISSIONS.values(), 1.0))
            changed = observation | {audit.PERMISSIONS["HNLT"]: 0.0, audit.PERMISSIONS["HP"]: 0.0}
            np.testing.assert_array_equal(enabled.control_rules(observation), denied.control_rules(changed))
        assert enabled.time == denied.time == 1800
    finally:
        enabled.close_bidding_log()
        denied.close_bidding_log()
    pd.testing.assert_frame_equal(pd.read_csv(enabled_path), pd.read_csv(denied_path))


def test_source_artifacts_remain_byte_identical(saved):
    run, *_ = saved
    before = {p.name: sha256(p) for p in run.directory.iterdir() if p.is_file()}
    audit.permission_tables(run)
    audit.market_permission_table(run)
    assert {p.name: sha256(p) for p in run.directory.iterdir() if p.is_file()} == before
